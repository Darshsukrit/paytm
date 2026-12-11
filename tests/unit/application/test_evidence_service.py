"""Application unit tests — EvidenceService chain integrity."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from rakshak_verify.application.services.evidence_service import EvidenceService


def _make_repo():
    repo = MagicMock()
    repo.create = AsyncMock(return_value=None)
    repo.get_by_verification_id = AsyncMock(return_value=[])
    repo.get_latest_chain_hash = AsyncMock(return_value=None)
    return repo


class TestEvidenceService:
    @pytest.mark.asyncio
    async def test_record_evidence(self):
        repo = _make_repo()
        svc = EvidenceService(evidence_repo=repo)

        result = await svc.record_evidence(
            verification_id="ver_1",
            previous_chain_hash="genesis",
            request_hash="req_hash",
            response_hash="resp_hash",
            raw_request="{}",
            raw_response="{}",
        )

        assert result.verification_id == "ver_1"
        assert result.chain_valid is True
        repo.create.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_chain_found(self):
        repo = _make_repo()
        mock_evidence = MagicMock()
        mock_evidence.verify_chain_integrity.return_value = True
        mock_evidence.id = "ev_1"
        mock_evidence.verification_id = "ver_1"
        mock_evidence.previous_chain_hash = "genesis"
        mock_evidence.request_hash = "req_hash"
        mock_evidence.response_hash = "resp_hash"
        mock_evidence.chain_hash = "chain_hash"
        mock_evidence.created_at = None

        repo.get_by_verification_id.return_value = [mock_evidence]
        svc = EvidenceService(evidence_repo=repo)

        result = await svc.get_chain("ver_1")
        assert result is not None
        assert result.chain_valid is True
        assert result.chain_length == 1

    @pytest.mark.asyncio
    async def test_get_chain_not_found(self):
        repo = _make_repo()
        repo.get_by_verification_id.return_value = []
        svc = EvidenceService(evidence_repo=repo)

        result = await svc.get_chain("ver_none")
        assert result is None

    @pytest.mark.asyncio
    async def test_verify_chain_true(self):
        repo = _make_repo()
        mock_evidence = MagicMock()
        mock_evidence.verify_chain_integrity.return_value = True
        mock_evidence.id = "ev_1"
        mock_evidence.verification_id = "ver_1"
        mock_evidence.previous_chain_hash = "genesis"
        mock_evidence.request_hash = "req_hash"
        mock_evidence.response_hash = "resp_hash"
        mock_evidence.chain_hash = "chain_hash"
        mock_evidence.created_at = None

        repo.get_by_verification_id.return_value = [mock_evidence]
        svc = EvidenceService(evidence_repo=repo)

        assert await svc.verify_chain("ver_1") is True

    @pytest.mark.asyncio
    async def test_verify_chain_false(self):
        repo = _make_repo()
        mock_evidence = MagicMock()
        mock_evidence.verify_chain_integrity.return_value = False
        mock_evidence.id = "ev_1"
        mock_evidence.verification_id = "ver_1"
        mock_evidence.previous_chain_hash = "genesis"
        mock_evidence.request_hash = "req_hash"
        mock_evidence.response_hash = "resp_hash"
        mock_evidence.chain_hash = "bad_hash"
        mock_evidence.created_at = None

        repo.get_by_verification_id.return_value = [mock_evidence]
        svc = EvidenceService(evidence_repo=repo)

        assert await svc.verify_chain("ver_1") is False

    def test_compute_chain_hash(self):
        svc = EvidenceService(evidence_repo=MagicMock())
        h = svc.compute_chain_hash("prev", "req", "resp")
        assert len(h) == 64  # SHA256 hex
        assert h == svc.compute_chain_hash("prev", "req", "resp")  # deterministic
