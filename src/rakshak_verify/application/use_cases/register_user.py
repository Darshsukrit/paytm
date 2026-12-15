"""RegisterUser use case — create a new merchant tenant user with an argon2id password."""

from __future__ import annotations

import asyncio

from argon2 import PasswordHasher

from rakshak_verify.application.repositories import UserRepository
from rakshak_verify.domain.entities.user import User
from rakshak_verify.domain.value_objects.role import Role


class RegisterUser:
    def __init__(self, user_repo: UserRepository, ph: PasswordHasher) -> None:
        self._user_repo = user_repo
        self._ph = ph

    async def execute(
        self,
        username: str,
        password: str,
        role: Role,
        merchant_id: str,
    ) -> User:
        """Register a new user. Raises ValueError if the username is taken."""
        existing = await self._user_repo.get_by_username(username)
        if existing is not None:
            raise ValueError(f"Username already taken: {username}")

        password_hash = await asyncio.to_thread(self._ph.hash, password)
        user = User.create(
            username=username,
            password_hash=password_hash,
            role=role,
            merchant_id=merchant_id,
        )
        return await self._user_repo.create(user)
