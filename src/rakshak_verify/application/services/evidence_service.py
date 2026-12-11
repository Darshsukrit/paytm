"""Evidence application service — evidence persistence and chain integrity.

Handles evidence record creation, retrieval, and read-time hash chain
verification (P1 finding: EvidenceService.verify_chain() called on GET
/evidence).
"""

from __future__ import annotations

from typing import Optional

from rakshak_verify.application.dto import EvidenceRecordDTO, EvidenceResponseDTO
from rakshak_verify.application.repositories import EvidenceRepository
from rakshak_verify.domain.entities.evidence import Evidence
from rakshak_verify.domain.value_objects.hash_chain import HashChain


def _evidence_dto(e: Evidence, chain_valid: bool) -> EvidenceRecordDTO:
    return EvidenceRecordDTO(
        evidence_id=e.id,
        verification_id=e.verification_id,
        previous_chain_hash=e.previous_chain_hash,
        request_hash=e.request_hash,
        response_hash=e.response_hash,
        chain_hash=e.chain_hash,
        created_at=e.created_at,
        chain_valid=chain_valid,
    )


class EvidenceService:
    """Evidence operations with cryptographic chain integrity verification."""

    def __init__(self, evidence_repo: EvidenceRepository) -> None:
        self._evidence_repo = evidence_repo

    async def record_evidence(
        self,
        verification_id: str,
        previous_chain_hash: str,
        request_hash: str,
        response_hash: str,
        raw_request: str,
        raw_response: str,
    ) -> EvidenceRecordDTO:
        """Create a new evidence link in the hash chain."""
        evidence = Evidence.create(
            verification_id=verification_id,
            previous_chain_hash=previous_chain_hash,
            request_hash=request_hash,
            response_hash=response_hash,
            raw_request=raw_request,
            raw_response=raw_response,
        )
        await self._evidence_repo.create(evidence)
        return _evidence_dto(evidence, chain_valid=True)

    async def get_chain(self, verification_id: str) -> Optional[EvidenceResponseDTO]:
        """Retrieve the full evidence chain with per-link integrity verification.

        Read-time chain verification: every link's chain_hash is recomputed
        and compared to the stored value. If any link fails, chain_valid is
        False.
        """
        records = await self._evidence_repo.get_by_verification_id(verification_id)
        if not records:
            return None

        record_dtos: list[EvidenceRecordDTO] = []
        chain_valid = True
        for e in records:
            valid = e.verify_chain_integrity()
            chain_valid = chain_valid and valid
            record_dtos.append(_evidence_dto(e, valid))

        return EvidenceResponseDTO(
            verification_id=verification_id,
            chain_valid=chain_valid,
            chain_length=len(record_dtos),
            records=record_dtos,
        )

    async def verify_chain(self, verification_id: str) -> bool:
        """Standalone chain integrity check. Returns True if all links valid."""
        chain = await self.get_chain(verification_id)
        return chain is not None and chain.chain_valid

    async def get_latest_chain_hash(self, verification_id: str) -> Optional[str]:
        """Return the most recent chain_hash for a verification, or None."""
        return await self._evidence_repo.get_latest_chain_hash(verification_id)

    @staticmethod
    def compute_chain_hash(previous_chain_hash: str, request_hash: str, response_hash: str) -> str:
        """Compute SHA256(previous_chain_hash + request_hash + response_hash)."""
        chain = HashChain(
            previous_chain_hash=previous_chain_hash,
            request_hash=request_hash,
            response_hash=response_hash,
        )
        return chain.chain_hash()
