"""First-administrator provisioning uses real persistence and password hashing."""

import pytest
from argon2 import PasswordHasher
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from rakshak_verify.infrastructure.database.models import Base
from rakshak_verify.infrastructure.database.models.merchant import MerchantModel
from rakshak_verify.infrastructure.database.models.user import UserModel
from rakshak_verify.provision import provision


@pytest.mark.asyncio
async def test_initial_administrator_and_duplicate_rollback(tmp_path, monkeypatch):
    database = "sqlite+aiosqlite:///" + str(tmp_path / "provision.db")
    monkeypatch.setenv("DATABASE_URL", database)
    monkeypatch.setenv("PAYTM_ADAPTER_MODE", "mock")
    monkeypatch.setenv("ENVIRONMENT", "development")
    engine = create_async_engine(database)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    merchant_id, user_id = await provision("Test merchant", "first_admin", "offline-admin-password")
    factory = async_sessionmaker(engine)
    async with factory() as session:
        user = await session.get(UserModel, user_id)
        merchant = await session.get(MerchantModel, merchant_id)
        assert user.role == "administrator"
        assert user.merchant_id == merchant_id
        assert user.to_entity().verify_password("offline-admin-password", PasswordHasher())
        assert not user.to_entity().verify_password("wrong-password", PasswordHasher())
        assert not merchant.to_entity().verify_api_key("anything", PasswordHasher())
    with pytest.raises(ValueError, match="Username already exists"):
        await provision("Should not be created", "first_admin", "another-password")
    async with factory() as session:
        assert await session.scalar(select(func.count()).select_from(MerchantModel)) == 1
    await engine.dispose()
