"""Operator-only first-tenant provisioning; never exposed through HTTP."""

from __future__ import annotations

import argparse
import asyncio
import getpass
import secrets
from datetime import datetime, timezone
from uuid import uuid4

from argon2 import PasswordHasher
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from rakshak_verify.infrastructure.config.settings import Settings
from rakshak_verify.infrastructure.database.models.merchant import MerchantModel
from rakshak_verify.infrastructure.database.models.user import UserModel


async def provision(merchant_name: str, username: str, password: str) -> tuple[str, str]:
    """Atomically create a merchant and its first administrator."""
    settings = Settings()
    engine = create_async_engine(settings.database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    merchant_id, user_id = str(uuid4()), str(uuid4())
    now = datetime.now(timezone.utc)
    password_hash = await asyncio.to_thread(PasswordHasher().hash, password)
    try:
        async with factory.begin() as session:
            existing = await session.scalar(
                select(UserModel.id).where(UserModel.username == username)
            )
            if existing is not None:
                raise ValueError("Username already exists")
            session.add(
                MerchantModel(
                    id=merchant_id,
                    name=merchant_name,
                    api_key_lookup=secrets.token_hex(32),
                    api_key_hash="disabled",
                    is_active=True,
                    version=0,
                    created_at=now,
                )
            )
            session.add(
                UserModel(
                    id=user_id,
                    username=username,
                    password_hash=password_hash,
                    role="administrator",
                    merchant_id=merchant_id,
                    is_active=True,
                    version=0,
                    created_at=now,
                )
            )
        return merchant_id, user_id
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create a merchant and initial tenant administrator"
    )
    parser.add_argument("--merchant-name", required=True)
    parser.add_argument("--username", required=True)
    args = parser.parse_args()
    if not (1 <= len(args.merchant_name.strip()) <= 255 and 3 <= len(args.username.strip()) <= 255):
        parser.error("Merchant name must be 1-255 characters and username 3-255 characters")
    password = getpass.getpass("Administrator password (at least 12 characters): ")
    if len(password) < 12 or password != getpass.getpass("Confirm password: "):
        parser.error("Passwords must match and contain at least 12 characters")
    merchant_id, user_id = asyncio.run(
        provision(args.merchant_name.strip(), args.username.strip(), password)
    )
    print(f"Created merchant {merchant_id} and administrator {user_id}")


if __name__ == "__main__":
    main()
