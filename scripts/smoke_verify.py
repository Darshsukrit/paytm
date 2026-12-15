"""Exercise Next.js BFF -> FastAPI -> PostgreSQL with synthetic local data.

Requires a migrated disposable PostgreSQL database and a frontend production build.
Set VERIFY_SMOKE_DATABASE_URL. Never contacts Gemini or Paytm.
"""

# Test assertions and fixed argv subprocesses; no shell or user-controlled command text.
# ruff: noqa: S101, S603
from __future__ import annotations

import asyncio
import json
import os
import secrets
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import httpx
from argon2 import PasswordHasher
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from rakshak_verify.infrastructure.database.models.merchant import MerchantModel
from rakshak_verify.infrastructure.database.models.user import UserModel

ROOT = Path(__file__).resolve().parents[1]


def png() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 120, 120, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress((b"\x00" + b"\xff" * 360) * 120))
        + chunk(b"IEND", b"")
    )


async def seed(url: str, username: str, password: str) -> None:
    engine = create_async_engine(url)
    factory = async_sessionmaker(engine)
    merchant_id = str(uuid4())
    now = datetime.now(timezone.utc)
    async with factory.begin() as session:
        session.add(
            MerchantModel(
                id=merchant_id,
                api_key_lookup=secrets.token_hex(32),
                api_key_hash="disabled",
                name="Disposable smoke merchant",
                is_active=True,
                version=0,
                created_at=now,
            )
        )
        session.add(
            UserModel(
                id=str(uuid4()),
                username=username,
                password_hash=PasswordHasher().hash(password),
                role="administrator",
                merchant_id=merchant_id,
                is_active=True,
                version=0,
                created_at=now,
            )
        )
    await engine.dispose()


def wait_ready(url: str, process: subprocess.Popen) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Smoke server exited before startup")
        try:
            if httpx.get(url, timeout=2).status_code < 500:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    raise RuntimeError("Smoke server startup timed out")


def main() -> None:
    database = os.environ["VERIFY_SMOKE_DATABASE_URL"]
    parsed = make_url(database)
    if parsed.host not in {"127.0.0.1", "localhost"} or parsed.database != "verify_test":
        raise ValueError("Smoke runner requires a local disposable database named verify_test")
    username, password = "smoke_" + uuid4().hex, secrets.token_urlsafe(24)
    asyncio.run(seed(database, username, password))
    environment = {
        **os.environ,
        "DATABASE_URL": database,
        "JWT_SECRET_KEY": secrets.token_urlsafe(48),
        "PAYTM_ADAPTER_MODE": "mock",
        "ENVIRONMENT": "development",
        "GEMINI_API_KEY": "",
        "BACKEND_API_URL": "http://127.0.0.1:18000",
        "NEXT_PUBLIC_AUTH_MODE": "backend",
    }
    rtk = shutil.which("rtk")
    node = shutil.which("node")
    if not rtk or not node:
        raise RuntimeError("rtk and node must be installed")
    processes = []
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with tempfile.TemporaryFile(mode="w+b") as log:
        try:
            backend = subprocess.Popen(
                [
                    rtk,
                    "proxy",
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "rakshak_verify.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "18000",
                ],
                cwd=ROOT,
                env=environment,
                stdout=log,
                stderr=log,
                creationflags=flags,
            )
            processes.append(backend)
            wait_ready("http://127.0.0.1:18000/openapi.json", backend)
            frontend = subprocess.Popen(
                [
                    rtk,
                    "proxy",
                    node,
                    "node_modules/next/dist/bin/next",
                    "start",
                    "--hostname",
                    "127.0.0.1",
                    "--port",
                    "13000",
                ],
                cwd=ROOT / "frontend",
                env=environment,
                stdout=log,
                stderr=log,
                creationflags=flags,
            )
            processes.append(frontend)
            wait_ready("http://127.0.0.1:13000/login", frontend)
            with httpx.Client(base_url="http://127.0.0.1:13000", timeout=90) as client:
                assert client.get("/api/verify").status_code == 401
                login = client.post(
                    "/api/auth/login", json={"username": username, "password": password}
                )
                assert login.status_code == 200, login.text
                assert "access_token" not in login.json()
                assert "httponly" in login.headers["set-cookie"].lower()
                assert client.get("/api/auth/me").status_code == 200
                create_body = {"order_id": "VERIFIED_" + uuid4().hex, "amount_paise": 1000}
                assert (
                    client.post(
                        "/api/verify",
                        json=create_body,
                        headers={"Origin": "https://untrusted.invalid"},
                    ).status_code
                    == 403
                )
                headers = {"Idempotency-Key": str(uuid4())}
                created = client.post("/api/verify", json=create_body, headers=headers)
                assert created.status_code == 201, created.text
                case_id = created.json()["case_id"]
                replay = client.post("/api/verify", json=create_body, headers=headers)
                assert replay.json()["case_id"] == case_id
                upload = client.post(
                    f"/api/verify/{case_id}/evidence",
                    files={"file": ("receipt.png", png(), "image/png")},
                )
                assert upload.status_code == 201, upload.text
                analysis = client.post(
                    f"/api/verify/{case_id}/analyze",
                    headers={"Idempotency-Key": str(uuid4())},
                    json={"evidence_id": upload.json()["evidence_id"]},
                )
                assert analysis.status_code == 200, analysis.text
                result = analysis.json()
                assert result["case"]["state"] == "VERIFIED", result
                assert result["case"]["is_simulated"] is True
                assert result["metadata"]["extraction_status"] == "NOT_CONFIGURED", result[
                    "metadata"
                ]
                assert result["candidate_claims"] is None
                detail = client.get(f"/api/verify/{case_id}")
                assert len(detail.json()["evidence"]) == 1
                assert any(
                    item["case_id"] == case_id for item in client.get("/api/verify").json()["items"]
                )
                audit = client.get(f"/api/verify/{case_id}/audit")
                assert audit.status_code == 200 and len(audit.json()["items"]) >= 4, audit.text
                print(
                    json.dumps(
                        {
                            "result": "passed",
                            "scope": "Next.js BFF + FastAPI + PostgreSQL",
                            "checks": [
                                "real password login",
                                "HttpOnly JWT cookie",
                                "unauthenticated rejection",
                                "cross-origin rejection",
                                "idempotent creation",
                                "private multipart upload",
                                "analysis POST",
                                "unconfigured Gemini",
                                "simulated provider provenance",
                                "case listing",
                                "case detail",
                                "audit retrieval",
                            ],
                        }
                    )
                )
        except Exception:
            log.seek(0)
            print(log.read().decode(errors="replace")[-12000:], file=sys.stderr)
            raise
        finally:
            for process in reversed(processes):
                if process.poll() is None:
                    if os.name == "nt":
                        subprocess.run(
                            [rtk, "proxy", "taskkill", "/PID", str(process.pid), "/T", "/F"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            check=False,
                        )
                    else:
                        process.terminate()
                    process.wait(timeout=15)


if __name__ == "__main__":
    main()
