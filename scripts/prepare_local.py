"""Prepare the Windows launcher configuration and bundled development database."""

import os
import secrets
import shutil
import socket
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from rakshak_verify.infrastructure.config.settings import Settings

ENV_PATH = Path(".env")
TEMPLATE_PATH = Path(".env.example")


def prepare_environment() -> Settings:
    if not ENV_PATH.exists():
        shutil.copyfile(TEMPLATE_PATH, ENV_PATH)
        print("Created local .env from .env.example.")

    local = dotenv_values(ENV_PATH)
    defaults = dotenv_values(TEMPLATE_PATH)
    additions = {}
    if not local.get("DATABASE_URL") and not os.getenv("DATABASE_URL"):
        additions["DATABASE_URL"] = defaults["DATABASE_URL"]
    if not local.get("JWT_SECRET_KEY") and not os.getenv("JWT_SECRET_KEY"):
        additions["JWT_SECRET_KEY"] = secrets.token_urlsafe(48)
    if additions:
        with ENV_PATH.open("a", encoding="utf-8") as env_file:
            for name, value in additions.items():
                env_file.write(f"\n{name}={value}\n")
        print("Filled missing local configuration in .env.")
    return Settings()


def prepare_database(settings: Settings) -> None:
    bundled_url = dotenv_values(TEMPLATE_PATH)["DATABASE_URL"]
    if settings.environment != "development" or settings.database_url != bundled_url:
        print("Using the configured database. Apply migrations separately if needed.")
        return

    url = make_url(settings.database_url)
    try:
        with socket.create_connection((url.host or "localhost", url.port or 5432), timeout=2):
            pass
    except OSError:
        docker = shutil.which("docker")
        if docker is None:
            raise RuntimeError(
                "Start Docker Desktop or a local PostgreSQL server on port 5432"
            ) from None
        print("Starting the bundled PostgreSQL service...", flush=True)
        subprocess.run(  # noqa: S603 - fixed Docker Compose command
            [docker, "compose", "up", "-d", "--wait", "--wait-timeout", "90", "db"],
            check=True,
        )

    print("Applying migrations to the local PostgreSQL database...", flush=True)
    subprocess.run(  # noqa: S603 - fixed Alembic command in the current virtual environment
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env={**os.environ, "DATABASE_URL": settings.database_url},
        check=True,
    )


def main() -> int:
    try:
        prepare_database(prepare_environment())
    except ValidationError as exc:
        print("Invalid backend configuration:", file=sys.stderr)
        for error in exc.errors(include_input=False, include_context=False, include_url=False):
            field = ".".join(map(str, error["loc"])) or "Settings"
            print(f"  {field}: {error['msg']}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError:
        print(
            "Local database setup failed. Check Docker Desktop and the database output above.",
            file=sys.stderr,
        )
        return 1
    except (OSError, RuntimeError) as exc:
        print(f"Local setup failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
