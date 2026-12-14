"""Integration tests — API endpoints with mocked database layer.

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

from rakshak_verify.api.deps import get_container_dep, get_current_merchant, get_db_session
from rakshak_verify.application.dto import (
    CreateVerificationResult,
    GetEvidenceResult,
    GetVerificationResult,
    VerifyResponseDTO,
)
from rakshak_verify.domain.entities.merchant import Merchant
from rakshak_verify.infrastructure.config.settings import Settings
from rakshak_verify.main import app


def _make_merchant() -> Merchant:
    return Merchant(
        id="merchant_1",
        api_key_lookup="lookup_hash",
        api_key_hash="argon2_hash",
        name="Test Merchant",
        is_active=True,
    )


def _make_container():
    container = MagicMock()
    container.settings = Settings(
        database_url="postgresql+asyncpg://test:test@localhost/test",
        paytm_adapter_mode="mock",
        jwt_secret_key="test_secret_key_do_not_use_in_production",
    )

    # Mock repositories — all awaited methods use AsyncMock so `await mock()`
    # returns the configured return_value directly.
    m_repo = MagicMock()
    m_repo.get_by_id = AsyncMock(return_value=_make_merchant())

    v_repo = MagicMock()
    v_repo.get_by_id = AsyncMock(return_value=None)
    v_repo.get_by_idempotency_key = AsyncMock(return_value=None)
    v_repo.create = AsyncMock(return_value=None)
    v_repo.update = AsyncMock(return_value=None)

    e_repo = MagicMock()
    e_repo.get_latest_chain_hash = AsyncMock(return_value=None)
    e_repo.create = AsyncMock(return_value=None)
    e_repo.get_by_verification_id = AsyncMock(return_value=[])

    a_repo = MagicMock()
    a_repo.create = AsyncMock(return_value=None)

    container.merchant_repo.return_value = m_repo
    container.verification_repo.return_value = v_repo
    container.evidence_repo.return_value = e_repo
    container.audit_repo.return_value = a_repo

    # Mock use cases
    create_uc = MagicMock()
    create_uc.execute = AsyncMock()

    get_uc = MagicMock()
    get_uc.execute = AsyncMock()

    get_ev_uc = MagicMock()
    get_ev_uc.execute = AsyncMock()

    container.create_verification_use_case.return_value = create_uc
    container.get_verification_use_case.return_value = get_uc
    container.get_evidence_use_case.return_value = get_ev_uc

    return container


def _dto() -> VerifyResponseDTO:
    return VerifyResponseDTO(
        verification_id="ver_1",
        merchant_id="merchant_1",
        order_id="order_123",
        amount_paise=1000,
        state="VERIFIED",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
        version=1,
    )


def _apply_overrides(container, merchant=None):
    def _container_dep(request: Request):
        return container

    app.dependency_overrides[get_container_dep] = _container_dep

    if merchant is not None:

        def _merchant_dep(request: Request):
            return merchant

        app.dependency_overrides[get_current_merchant] = _merchant_dep
    else:
        # Real auth runs → missing X-API-Key yields 401
        app.dependency_overrides.pop(get_current_merchant, None)

    async def _session():
        yield None

    app.dependency_overrides[get_db_session] = _session


@pytest.fixture
def client():
    container = _make_container()
    _apply_overrides(container, _make_merchant())
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


class TestCreateVerificationAPI:
    def test_create_verification_success(self, client):
        container = _make_container()
        _apply_overrides(container, _make_merchant())
        container.create_verification_use_case.return_value.execute.return_value = (
            CreateVerificationResult(verification=_dto(), state_changed=True)
        )

        response = client.post(
            "/v1/verify",
            json={
                "order_id": "order_123",
                "amount_paise": 1000,
            },
            headers={
                "X-API-Key": "test_key",
                "Idempotency-Key": "key-1234567890123456",
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["order_id"] == "order_123"
        assert data["amount_paise"] == 1000
        assert data["state"] == "VERIFIED"

    def test_create_verification_missing_api_key(self, client):
        container = _make_container()
        _apply_overrides(container)  # real auth runs → 401 without X-API-Key

        response = client.post(
            "/v1/verify",
            json={"order_id": "order_123", "amount_paise": 1000},
        )
        assert response.status_code == 401

    def test_create_verification_invalid_idempotency_key(self, client):
        container = _make_container()
        _apply_overrides(container, _make_merchant())

        response = client.post(
            "/v1/verify",
            json={
                "order_id": "order_123",
                "amount_paise": 1000,
            },
            headers={
                "X-API-Key": "test_key",
                "Idempotency-Key": "short",
            },
        )
        assert response.status_code == 400
        data = response.json()
        assert "idempotency" in data["title"].lower()

    def test_create_verification_negative_amount(self, client):
        response = client.post(
            "/v1/verify",
            json={"order_id": "order_123", "amount_paise": -1},
            headers={"X-API-Key": "test_key"},
        )
        assert response.status_code == 422


class TestGetVerificationAPI:
    def test_get_verification_success(self, client):
        container = _make_container()
        _apply_overrides(container, _make_merchant())
        container.get_verification_use_case.return_value.execute.return_value = (
            GetVerificationResult(verification=_dto())
        )

        response = client.get(
            "/v1/verify/ver_1",
            headers={"X-API-Key": "test_key"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["verification_id"] == "ver_1"

    def test_get_verification_not_found(self, client):
        container = _make_container()
        _apply_overrides(container, _make_merchant())
        container.get_verification_use_case.return_value.execute.return_value = (
            GetVerificationResult()
        )

        response = client.get(
            "/v1/verify/ver_none",
            headers={"X-API-Key": "test_key"},
        )
        assert response.status_code == 404


class TestGetEvidenceAPI:
    def test_get_evidence_empty(self, client):
        container = _make_container()
        _apply_overrides(container, _make_merchant())
        container.get_evidence_use_case.return_value.execute.return_value = GetEvidenceResult()
        container.get_verification_use_case.return_value.execute.return_value = MagicMock(
            verification=MagicMock()
        )

        response = client.get(
            "/v1/verify/ver_1/evidence",
            headers={"X-API-Key": "test_key"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["chain_valid"] is True
        assert data["chain_length"] == 0
        assert data["records"] == []
