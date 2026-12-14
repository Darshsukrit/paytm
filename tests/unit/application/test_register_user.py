"""Application unit tests — RegisterUser use case."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from rakshak_verify.application.use_cases.register_user import RegisterUser
from rakshak_verify.domain.value_objects.role import Role


def _make_repo(existing=None):
    repo = MagicMock()
    repo.get_by_username = AsyncMock(return_value=existing)
    repo.create = AsyncMock(side_effect=lambda user: user)
    return repo


def _make_ph():
    ph = MagicMock()
    ph.hash = MagicMock(return_value="argon2id_hash")
    return ph


class TestRegisterUser:
    @pytest.mark.asyncio
    async def test_register_success(self):
        repo = _make_repo()
        ph = _make_ph()
        uc = RegisterUser(user_repo=repo, ph=ph)

        user = await uc.execute(
            username="alice",
            password="Secret1234",
            role=Role.MERCHANT,
            merchant_id="merchant_1",
        )

        repo.get_by_username.assert_awaited_once_with("alice")
        ph.hash.assert_called_once_with("Secret1234")
        repo.create.assert_awaited_once()
        assert user.username == "alice"
        assert user.password_hash == "argon2id_hash"
        assert user.role == Role.MERCHANT
        assert user.merchant_id == "merchant_1"
        assert user.is_active is True

    @pytest.mark.asyncio
    async def test_register_duplicate_username(self):
        existing = MagicMock()
        repo = _make_repo(existing=existing)
        ph = _make_ph()
        uc = RegisterUser(user_repo=repo, ph=ph)

        with pytest.raises(ValueError, match="already taken"):
            await uc.execute(
                username="alice",
                password="Secret1234",
                role=Role.MERCHANT,
                merchant_id="merchant_1",
            )

        repo.get_by_username.assert_awaited_once_with("alice")
        ph.hash.assert_not_called()
        repo.create.assert_not_awaited()
