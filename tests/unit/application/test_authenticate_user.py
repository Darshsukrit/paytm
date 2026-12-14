"""Application unit tests — AuthenticateUser use case."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from rakshak_verify.application.use_cases.authenticate_user import AuthenticateUser


def _make_repo(user=None):
    repo = MagicMock()
    repo.get_by_username = AsyncMock(return_value=user)
    return repo


def _make_ph(verify_result=True):
    ph = MagicMock()
    ph.verify = MagicMock(return_value=verify_result)
    return ph


def _make_user(active=True):
    user = MagicMock()
    user.is_active = active
    user.verify_password = MagicMock(return_value=True)
    return user


class TestAuthenticateUser:
    @pytest.mark.asyncio
    async def test_authenticate_success(self):
        user = _make_user(active=True)
        repo = _make_repo(user=user)
        ph = _make_ph(verify_result=True)
        uc = AuthenticateUser(user_repo=repo, ph=ph)

        result = await uc.execute(username="alice", password="Secret1234")

        repo.get_by_username.assert_awaited_once_with("alice")
        user.verify_password.assert_called_once_with("Secret1234", ph)
        assert result is user

    @pytest.mark.asyncio
    async def test_authenticate_unknown_user(self):
        repo = _make_repo(user=None)
        ph = _make_ph(verify_result=True)
        uc = AuthenticateUser(user_repo=repo, ph=ph)

        result = await uc.execute(username="alice", password="Secret1234")

        assert result is None
        ph.verify.assert_not_called()

    @pytest.mark.asyncio
    async def test_authenticate_inactive_user(self):
        user = _make_user(active=False)
        repo = _make_repo(user=user)
        ph = _make_ph(verify_result=True)
        uc = AuthenticateUser(user_repo=repo, ph=ph)

        result = await uc.execute(username="alice", password="Secret1234")

        assert result is None
        user.verify_password.assert_not_called()

    @pytest.mark.asyncio
    async def test_authenticate_wrong_password(self):
        user = _make_user(active=True)
        user.verify_password = MagicMock(return_value=False)
        repo = _make_repo(user=user)
        ph = _make_ph(verify_result=False)
        uc = AuthenticateUser(user_repo=repo, ph=ph)

        result = await uc.execute(username="alice", password="WrongPassword")

        assert result is None
