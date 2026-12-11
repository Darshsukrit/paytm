"""Evidence domain entity — immutable cryptographic evidence record.

Each evidence event is a link in the SHA256 hash chain. The chain_hash is
computed as SHA256(previous_chain_hash + request_hash + response_hash).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from rakshak_verify.domain.value_objects.hash_chain import HashChain


@dataclass(slots=True)
class Evidence:
    """Immutable evidence record linked via SHA256 hash chain."""

    id: str
    verification_id: str
    previous_chain_hash: str
    request_hash: str
    response_hash: str
    chain_hash: str
    raw_request: str
    raw_response: str
    created_at: datetime

    @classmethod
    def create(
        cls,
        verification_id: str,
        previous_chain_hash: str,
        request_hash: str,
        response_hash: str,
        raw_request: str,
        raw_response: str,
    ) -> "Evidence":
        chain = HashChain(
            previous_chain_hash=previous_chain_hash,
            request_hash=request_hash,
            response_hash=response_hash,
        )
        return cls(
            id=str(uuid4()),
            verification_id=verification_id,
            previous_chain_hash=previous_chain_hash,
            request_hash=request_hash,
            response_hash=response_hash,
            chain_hash=chain.chain_hash(),
            raw_request=raw_request,
            raw_response=raw_response,
            created_at=datetime.now(timezone.utc),
        )

    def verify_chain_integrity(self) -> bool:
        """Recompute chain_hash and confirm it matches the stored value."""
        chain = HashChain(
            previous_chain_hash=self.previous_chain_hash,
            request_hash=self.request_hash,
            response_hash=self.response_hash,
        )
        return chain.chain_hash() == self.chain_hash
