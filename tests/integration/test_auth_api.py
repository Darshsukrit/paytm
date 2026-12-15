"""Integration tests — auth API endpoints with mocked database layer.

Tests the full request/response flow through FastAPI routes with
repository dependencies overridden. Real PostgreSQL integration tests
can be added via testcontainers when a Docker daemon is available.
"""

from __future__ import annotations

import os
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/test")

from rakshak_verify.api.deps import get_container_dep, get_current_user, get_db_session
from rakshak_verify.domain.entities.user import User
from rakshak_verify.domain.value_objects.role import Role
from rakshak_verify.infrastructure.config.settings import Settings
from rakshak_verify.main import app


def _make_user():
    user = MagicMock(spec=User)
    user.id = "user_1"
    user.username = "alice"
    user.role = Role.MERCHANT
    user.merchant_id = "merchant_1"
    user.is_active = True
    user.created_at = datetime(2024, 1, 1, 0, 0, 0)
    return user


def _make_container():
    container = MagicMock()
    container.settings = Settings(
        database_url="postgresql+asyncpg://test:test@localhost/test",
        paytm_adapter_mode="mock",
        jwt_secret_key="test_secret_key_do_not_use_in_production",
        jwt_algorithm="HS256",
        jwt_access_token_expire_minutes=30,
    )

    u_repo = MagicMock()
    u_repo.get_by_username = AsyncMock(return_value=None)
    u_repo.create = AsyncMock()
    container.user_repo.return_value = u_repo

    register_uc = MagicMock()
    register_uc.execute = AsyncMock(return_value=_make_user())
    container.register_user_use_case.return_value = register_uc

    auth_uc = MagicMock()
    auth_uc.execute = AsyncMock(return_value=_make_user())
    container.authenticate_user_use_case.return_value = auth_uc

    return container


def _apply_overrides(container, user=None):
    def _container_dep(request: Request):
        return container

    app.dependency_overrides[get_container_dep] = _container_dep

    if user is not None:

        def _user_dep(request: Request):
            return user

        app.dependency_overrides[get_current_user] = _user_dep
    else:
        app.dependency_overrides.pop(get_current_user, None)

    async def _session():
        yield None

    app.dependency_overrides[get_db_session] = _session


@pytest.fixture
def client():
    container = _make_container()
    _apply_overrides(container, _make_user())
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


class TestRegisterAPI:
    def test_register_success(self, client):
        container = _make_container()
        admin = _make_user()
        admin.role = Role.ADMINISTRATOR
        _apply_overrides(container, admin)
        container.register_user_use_case.return_value.execute.return_value = _make_user()

        response = client.post(
            "/auth/register",
            json={
                "username": "alice",
                "password": "Secret1234",
                "role": "merchant",
                "merchant_id": "merchant_1",
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["username"] == "alice"
        assert data["role"] == "merchant"
        assert data["merchant_id"] == "merchant_1"
        assert data["is_active"] is True

    def test_register_duplicate_username(self, client):
        container = _make_container()
        admin = _make_user()
        admin.role = Role.ADMINISTRATOR
        _apply_overrides(container, admin)
        container.register_user_use_case.return_value.execute.side_effect = ValueError(
            "Username already taken: alice"
        )

        response = client.post(
            "/auth/register",
            json={
                "username": "alice",
                "password": "Secret1234",
                "role": "merchant",
                "merchant_id": "merchant_1",
            },
        )

        assert response.status_code == 409

    def test_register_invalid_role(self, client):
        container = _make_container()
        admin = _make_user()
        admin.role = Role.ADMINISTRATOR
        _apply_overrides(container, admin)

        response = client.post(
            "/auth/register",
            json={
                "username": "alice",
                "password": "Secret1234",
                "role": "not_a_role",
                "merchant_id": "merchant_1",
            },
        )

        assert response.status_code == 400
        data = response.json()
        assert "role" in data["title"].lower()


class TestLoginAPI:
    def test_login_success(self, client):
        container = _make_container()
        _apply_overrides(container)
        container.authenticate_user_use_case.return_value.execute.return_value = _make_user()

        response = client.post(
            "/auth/login",
            json={"username": "alice", "password": "Secret1234"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["token_type"] == "bearer"
        assert isinstance(data["access_token"], str) and len(data["access_token"]) > 0
        assert data["user"]["username"] == "alice"
        assert data["user"]["role"] == "merchant"

    def test_login_invalid_credentials(self, client):
        container = _make_container()
        _apply_overrides(container)
        container.authenticate_user_use_case.return_value.execute.return_value = None

        response = client.post(
            "/auth/login",
            json={"username": "alice", "password": "WrongPassword"},
        )

        assert response.status_code == 401


class TestMeAPI:
    def test_get_me_success(self, client):
        response = client.get("/auth/me")
        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "alice"
        assert data["role"] == "merchant"
        assert data["merchant_id"] == "merchant_1"

    def test_get_me_unauthenticated(self, client):
        container = _make_container()
        _apply_overrides(container)  # real auth runs → 401 without Authorization header

        response = client.get("/auth/me")
        assert response.status_code == 401


class TestLogoutAPI:
    def test_logout_no_content(self, client):
        response = client.post("/auth/logout")
        assert response.status_code == 204
