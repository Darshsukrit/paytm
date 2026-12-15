"""AuthenticateUser use case — verify username + argon2id password and return the user."""

from __future__ import annotations

import asyncio

from argon2 import PasswordHasher

from rakshak_verify.application.repositories import UserRepository
from rakshak_verify.domain.entities.user import User


class AuthenticateUser:
    def __init__(self, user_repo: UserRepository, ph: PasswordHasher) -> None:
        self._user_repo = user_repo
        self._ph = ph

    async def execute(self, username: str, password: str) -> User | None:
        """Return the authenticated user, or None if credentials are invalid."""
        user = await self._user_repo.get_by_username(username)
        if user is None or not user.is_active:
            return None
        if not await asyncio.to_thread(user.verify_password, password, self._ph):
            return None
        return user
