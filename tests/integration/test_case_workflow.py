"""Real SQLAlchemy + HTTP + JWT + AI extraction, with only external providers faked."""

import asyncio
import hashlib
import json
import os
import struct
import zlib
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import paytmchecksum
import pytest
import pytest_asyncio
from argon2 import PasswordHasher
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from rakshak_verify.api import deps
from rakshak_verify.api.routes import cases as case_routes
from rakshak_verify.domain.exceptions import ProviderUnavailableError
from rakshak_verify.domain.services.ai_provider_protocol import RawProviderExtraction
from rakshak_verify.domain.services.paytm_adapter_protocol import PaytmAdapterResult
from rakshak_verify.domain.value_objects.verification_state import VerificationState
from rakshak_verify.infrastructure.auth.tokens import create_access_token
from rakshak_verify.infrastructure.config.ai_settings import AISettings
from rakshak_verify.infrastructure.config.settings import Settings
from rakshak_verify.infrastructure.database.models import Base
from rakshak_verify.infrastructure.database.models.case_evidence import ExtractionModel
from rakshak_verify.infrastructure.database.models.merchant import MerchantModel
from rakshak_verify.infrastructure.database.models.user import UserModel
from rakshak_verify.infrastructure.di import Container
from rakshak_verify.main import app
from rakshak_verify.modules.ai_gateway.gateway import AIGateway

URL = "/api/v1/verify/cases"


def png() -> bytes:
    def chunk(kind, data):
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


class FakeAI:
    provider_name = "gemini"
    model_version = "offline-test"
    calls = 0

    async def extract_raw(self, content, mime_type, correlation_id):
        self.calls += 1
        return RawProviderExtraction(
            json.dumps({"amount_in_paise": 1000, "utr_reference": "UTR123", "currency": "INR"}),
            "gemini",
            self.model_version,
        )

    async def aclose(self):
        pass


@pytest_asyncio.fixture
async def api(tmp_path, monkeypatch):
    postgres = os.environ.get("VERIFY_TEST_DATABASE_URL")
    schema = "verify_test_" + uuid4().hex
    if postgres:
        admin_engine = create_async_engine(postgres)
        async with admin_engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        engine = create_async_engine(
            postgres, connect_args={"server_settings": {"search_path": schema}}
        )
    else:
        engine = create_async_engine("sqlite+aiosqlite:///" + str(tmp_path / "verify.db"))
    async with engine.begin() as connection:
        if postgres:
            from alembic import command
            from alembic.config import Config

            def migrate(sync_connection):
                config = Config("alembic.ini")
                config.attributes["connection"] = sync_connection
                command.upgrade(config, "head")

            await connection.run_sync(migrate)
        else:
            await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def sessions():
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def db_dependency():
        async with sessions() as session:
            yield session

    settings = Settings(
        database_url="sqlite+aiosqlite://",
        jwt_secret_key="test-secret-with-at-least-thirty-two-characters",
        paytm_adapter_mode="mock",
    )
    container = Container(settings)
    container._ph = PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1)
    password_hash = container._ph.hash("offline-only-test-password")
    adapter = AsyncMock()
    adapter.query_order_status.return_value = PaytmAdapterResult(
        order_id="order_1",
        state=VerificationState.VERIFIED,
        provider_order_id="txn_1",
        amount_paise=1000,
        error_code=None,
        error_message=None,
        raw_request="{}",
        raw_response='{"status":"TXN_SUCCESS"}',
    )
    container._paytm_adapter = adapter
    ai = FakeAI()
    monkeypatch.setattr(
        case_routes,
        "AIGateway",
        lambda storage: AIGateway(
            storage,
            settings=AISettings(),
            adapter=ai,
        ),
    )
    monkeypatch.setattr(deps, "get_session", sessions)
    monkeypatch.setattr(app.state, "container", container, raising=False)
    app.dependency_overrides[deps.get_db_session] = db_dependency
    app.dependency_overrides[deps.get_container_dep] = lambda: container
    now = datetime.now(timezone.utc)
    async with sessions() as session:
        for tenant in ("merchant_a", "merchant_b"):
            session.add(
                MerchantModel(
                    id=tenant,
                    api_key_lookup=tenant,
                    api_key_hash="unused",
                    name=tenant,
                    is_active=True,
                    version=0,
                    created_at=now,
                )
            )
            for role in ("merchant", "administrator", "support_agent"):
                session.add(
                    UserModel(
                        id=tenant + "_" + role,
                        username=tenant + "_" + role,
                        password_hash=password_hash,
                        role=role,
                        merchant_id=tenant,
                        is_active=True,
                        version=0,
                        created_at=now,
                    )
                )

    def headers(tenant="merchant_a", role="merchant", key="case-key-123456789"):
        return {
            "Authorization": "Bearer " + create_access_token(tenant + "_" + role, settings),
            "Idempotency-Key": key,
        }

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client, headers, adapter, ai, sessions, settings
    app.dependency_overrides.clear()
    await engine.dispose()
    if postgres:
        async with admin_engine.begin() as connection:
            await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        await admin_engine.dispose()


async def create_and_upload(client, headers):
    created = await client.post(
        URL, headers=headers(), json={"order_id": "order_1", "amount_paise": 1000}
    )
    assert created.status_code == 201, created.text
    case_id = created.json()["case_id"]
    upload = await client.post(
        URL + "/" + case_id + "/evidence",
        headers=headers(),
        files={"file": ("receipt.png", png(), "image/png")},
    )
    assert upload.status_code == 201, upload.text
    return case_id, upload.json()


@pytest.mark.asyncio
async def test_end_to_end_persistence_and_replay(api):
    client, headers, provider, ai, sessions, _ = api
    case_id, evidence = await create_and_upload(client, headers)
    assert evidence["sha256"] == hashlib.sha256(png()).hexdigest()
    assert (await client.get(URL + "/" + case_id, headers=headers())).json()["state"] == "PENDING"
    provider.query_order_status.assert_not_called()
    endpoint = URL + "/" + case_id + "/analyze"
    body = {"evidence_id": evidence["evidence_id"]}
    response = await client.post(endpoint, headers=headers(), json=body)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["case"]["state"] == "VERIFIED"
    assert data["metadata"]["extraction_status"] == "EXTRACTED"
    assert data["untrusted"] is True
    replay = await client.post(endpoint, headers=headers(), json=body)
    assert replay.json() == data
    assert ai.calls == 1
    provider.query_order_status.assert_awaited_once()
    async with sessions() as session:
        stored = (await session.scalars(select(ExtractionModel))).one()
        assert stored.evidence_sha256 == evidence["sha256"]
        assert stored.schema_valid
    history = await client.get(URL, headers=headers())
    assert history.json()["items"][0]["case_id"] == case_id
    audit = await client.get(URL + "/" + case_id + "/audit", headers=headers())
    actions = {event["action"] for event in audit.json()["items"]}
    assert {"evidence_uploaded", "evidence_analyzed", "claims_reconciled"} <= actions
    assert (await client.get(endpoint, headers=headers())).status_code == 405


@pytest.mark.asyncio
async def test_tenant_isolation_auth_and_registration(api):
    client, headers, provider, ai, _, _ = api
    case_id, evidence = await create_and_upload(client, headers)
    assert (await client.get(URL)).status_code == 401
    for suffix in ("", "/audit"):
        response = await client.get(URL + "/" + case_id + suffix, headers=headers("merchant_b"))
        assert response.status_code == 404
    response = await client.post(
        URL + "/" + case_id + "/analyze",
        headers=headers("merchant_b"),
        json={"evidence_id": evidence["evidence_id"]},
    )
    assert response.status_code == 404
    assert (await client.get(URL, headers=headers("merchant_b"))).json()["items"] == []
    assert ai.calls == 0
    provider.query_order_status.assert_not_called()
    body = {
        "username": "attacker",
        "password": "long-enough-password",
        "role": "administrator",
        "merchant_id": "merchant_a",
    }
    assert (await client.post("/auth/register", json=body)).status_code == 401
    assert (await client.post("/auth/register", headers=headers(), json=body)).status_code == 403
    assert (
        await client.post(
            "/auth/register", headers=headers("merchant_b", "administrator"), json=body
        )
    ).status_code == 403
    assert (
        await client.post(
            URL, headers=headers(role="support_agent"), json={"order_id": "x", "amount_paise": 1}
        )
    ).status_code == 403


@pytest.mark.asyncio
async def test_idempotency_validation_and_upload_rejection(api):
    client, headers, _, _, _, _ = api
    case_id, evidence = await create_and_upload(client, headers)
    duplicate = await client.post(
        URL, headers=headers(), json={"order_id": "order_1", "amount_paise": 1000}
    )
    assert duplicate.json()["case_id"] == case_id
    assert (
        await client.post(URL, headers=headers(), json={"order_id": "order_1", "amount_paise": 999})
    ).status_code == 409
    assert (
        await client.post(
            URL, headers=headers("merchant_b"), json={"order_id": "order_1", "amount_paise": 1000}
        )
    ).status_code == 201
    assert (
        await client.post(URL, headers=headers(), json={"order_id": "x", "amount_paise": True})
    ).status_code == 422
    endpoint = URL + "/" + case_id + "/evidence"
    duplicate = await client.post(
        endpoint, headers=headers(), files={"file": ("x", png(), "application/octet-stream")}
    )
    assert duplicate.json()["evidence_id"] == evidence["evidence_id"]
    assert (
        await client.post(
            endpoint, headers=headers(), files={"file": ("fake.png", b"not an image", "image/png")}
        )
    ).status_code == 422
    assert (
        await client.post(
            endpoint, headers=headers(), files={"file": ("big", b"x" * (10 * 1024 * 1024 + 1))}
        )
    ).status_code == 413


@pytest.mark.asyncio
@pytest.mark.parametrize("result", ["timeout", "mismatch", "pending"])
async def test_ai_cannot_confirm_payment(api, result):
    client, headers, provider, ai, _, _ = api
    case_id, evidence = await create_and_upload(client, headers)
    if result == "timeout":
        provider.query_order_status.side_effect = ProviderUnavailableError(
            "timeout secret=never-return"
        )
        expected = "PROVIDER_UNAVAILABLE"
    else:
        original = provider.query_order_status.return_value
        from dataclasses import replace

        provider.query_order_status.return_value = replace(
            original,
            amount_paise=999 if result == "mismatch" else 1000,
            state=VerificationState.PENDING if result == "pending" else VerificationState.VERIFIED,
        )
        expected = "MISMATCH" if result == "mismatch" else "PENDING"
    response = await client.post(
        URL + "/" + case_id + "/analyze",
        headers=headers(),
        json={"evidence_id": evidence["evidence_id"]},
    )
    assert response.status_code == 200, response.text
    assert response.json()["case"]["state"] == expected
    assert "never-return" not in response.text
    assert ai.calls == 1


@pytest.mark.asyncio
async def test_webhook_signature_scope_and_dedup(api):
    client, headers, provider, _, _, settings = api
    case_id, _ = await create_and_upload(client, headers)
    settings.paytm_adapter_mode = "live"
    settings.paytm_merchant_id = "provider_mid"
    settings.paytm_merchant_key = "1234567890123456"
    settings.paytm_tenant_id = "merchant_a"
    payload = {
        "MID": "provider_mid",
        "ORDERID": "order_1",
        "TXNID": "txn_1",
        "STATUS": "TXN_SUCCESS",
    }
    assert (await client.post("/webhooks/paytm", data=payload)).status_code == 401
    provider.query_order_status.assert_not_called()
    payload["CHECKSUMHASH"] = paytmchecksum.generateSignature(payload, settings.paytm_merchant_key)
    response = await client.post("/webhooks/paytm", data=payload)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "processed"
    assert (await client.post("/webhooks/paytm", data=payload)).json()["status"] == "idempotent"
    provider.query_order_status.assert_awaited_once()
    assert (await client.get(URL + "/" + case_id, headers=headers())).json()["state"] == "VERIFIED"


@pytest.mark.asyncio
async def test_postgres_concurrent_idempotency(api):
    if not os.environ.get("VERIFY_TEST_DATABASE_URL"):
        pytest.skip("PostgreSQL is required to test row locking")
    client, headers, provider, ai, _, _ = api
    responses = await asyncio.gather(
        *[
            client.post(URL, headers=headers(), json={"order_id": "order_1", "amount_paise": 1000})
            for _ in range(4)
        ]
    )
    assert {response.status_code for response in responses} == {201}
    assert len({response.json()["case_id"] for response in responses}) == 1
    case_id = responses[0].json()["case_id"]
    uploaded = await client.post(
        URL + "/" + case_id + "/evidence",
        headers=headers(),
        files={"file": ("receipt.png", png(), "image/png")},
    )
    analyses = await asyncio.gather(
        *[
            client.post(
                URL + "/" + case_id + "/analyze",
                headers=headers(),
                json={"evidence_id": uploaded.json()["evidence_id"]},
            )
            for _ in range(4)
        ]
    )
    assert {response.status_code for response in analyses} == {200}
    assert ai.calls == 1
    provider.query_order_status.assert_awaited_once()


@pytest.mark.asyncio
async def test_real_password_login_and_admin_provisioning(api):
    client, headers, _, _, _, _ = api
    login = await client.post(
        "/auth/login",
        json={"username": "merchant_a_merchant", "password": "offline-only-test-password"},
    )
    assert login.status_code == 200
    assert (
        await client.get(URL, headers={"Authorization": "Bearer " + login.json()["access_token"]})
    ).status_code == 200
    assert (
        await client.post(
            "/auth/login", json={"username": "merchant_a_merchant", "password": "wrong-password"}
        )
    ).status_code == 401
    registered = await client.post(
        "/auth/register",
        headers=headers(role="administrator"),
        json={
            "username": "new_merchant_user",
            "password": "new-offline-test-password",
            "merchant_id": "merchant_a",
            "role": "merchant",
        },
    )
    assert registered.status_code == 201
    assert (
        await client.post(
            "/auth/login",
            json={"username": "new_merchant_user", "password": "new-offline-test-password"},
        )
    ).status_code == 200


@pytest.mark.asyncio
async def test_simulation_provenance_survives_config_change(api):
    client, headers, provider, _, _, settings = api
    case_id, evidence = await create_and_upload(client, headers)
    path = URL + "/" + case_id
    result = await client.post(
        path + "/analyze", headers=headers(), json={"evidence_id": evidence["evidence_id"]}
    )
    assert result.json()["case"]["state"] == "VERIFIED"
    assert result.json()["case"]["is_simulated"] is True
    settings.paytm_adapter_mode = "live"
    assert (await client.get(path, headers=headers())).json()["is_simulated"] is True
    replay = await client.post(
        path + "/analyze",
        headers=headers(key="fresh-analysis-key"),
        json={"evidence_id": evidence["evidence_id"]},
    )
    assert replay.json()["case"]["is_simulated"] is True
    provider.query_order_status.assert_awaited_once()
