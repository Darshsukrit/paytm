"""HashChain — SHA256 hash-linked evidence chain.

chain_hash = SHA256(previous_chain_hash + request_hash + response_hash)
Genesis block: previous_chain_hash = "genesis"
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

GENESIS_HASH = "genesis"


@dataclass(frozen=True, slots=True)
class HashChain:
    """Immutable hash chain record for a single evidence event."""

    previous_chain_hash: str
    request_hash: str
    response_hash: str

    @classmethod
    def genesis(cls) -> "HashChain":
        """Return the genesis chain link (no prior state, no request/response)."""
        return cls(
            previous_chain_hash=GENESIS_HASH,
            request_hash="",
            response_hash="",
        )

    def chain_hash(self) -> str:
        """SHA256 over previous_chain_hash + request_hash + response_hash."""
        payload = self.previous_chain_hash + self.request_hash + self.response_hash
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def next(self, request_hash: str, response_hash: str) -> "HashChain":
        """Advance the chain by one link."""
        return HashChain(
            previous_chain_hash=self.chain_hash(),
            request_hash=request_hash,
            response_hash=response_hash,
        )

    def __post_init__(self) -> None:
        if not self.previous_chain_hash or not isinstance(self.previous_chain_hash, str):
            raise ValueError("previous_chain_hash must be a non-empty string")
        if not isinstance(self.request_hash, str):
            raise TypeError("request_hash must be a str")
        if not isinstance(self.response_hash, str):
            raise TypeError("response_hash must be a str")

    def __str__(self) -> str:
        return f"HashChain(prev={self.previous_chain_hash[:8]}..., hash={self.chain_hash()[:8]}...)"
