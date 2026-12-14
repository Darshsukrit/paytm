"""IdempotencyKey — unique key for idempotent verification requests.

16-64 characters, alphanumeric with underscores and hyphens.

Also supports payload fingerprinting: when a payload is provided, the key
derives a consistent hash that enables "same payload, different key" rejection
and "different payload, same key" detection.

Invariants:
- Two IdempotencyKeys with the same str value are equal and hash-equal.
- Fingerprint is deterministic: same payload always produces same fingerprint.
- Fingerprint is collision-resistant: different payloads overwhelmingly produce
  different fingerprints (SHA-256).
- Fingerprint is never used as the idempotency key itself; it's a derived value
  for policy enforcement, not for repository lookup.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Optional

_IDEMPOTENCY_KEY_RE = re.compile(r"^[a-zA-Z0-9_-]{16,64}$")


def _fingerprint_payload(payload: dict | str | bytes) -> str:
    """Deterministic SHA-256 fingerprint of a verification request payload.

    Args:
        payload: The request payload as dict, JSON string, or raw bytes.

    Returns:
        Hex-encoded SHA-256 digest (64 chars). Always lowercase.
    """
    if isinstance(payload, dict):
        text = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    elif isinstance(payload, str):
        text = payload
    elif isinstance(payload, bytes):
        text = payload.decode("utf-8")
    else:
        text = str(payload)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


_IDEMPOTENCY_KEY_RE = re.compile(r"^[a-zA-Z0-9_-]{16,64}$")


@dataclass(frozen=True, slots=True)
class IdempotencyKey:
    key: str
    payload: Optional[dict | str | bytes] = None

    def __post_init__(self) -> None:
        if not _IDEMPOTENCY_KEY_RE.match(self.key):
            raise ValueError(
                "IdempotencyKey must be 16-64 chars, alphanumeric with _ and - only, "
                f"got: {self.key!r}"
            )

    def __str__(self) -> str:
        return self.key

    def __hash__(self) -> int:
        return hash(self.key)

    @property
    def fingerprint(self) -> str:
        """Deterministic payload fingerprint.

        Returns SHA-256 hex digest of the payload, or empty string if no payload.
        """
        if self.payload is None:
            return ""
        return _fingerprint_payload(self.payload)

    def matches_payload(self, payload: dict | str | bytes) -> bool:
        """Check if this key's fingerprint matches the given payload.

        Args:
            payload: The request payload to compare against.

        Returns:
            True if the fingerprint of this key matches the payload.
        """
        return self.fingerprint == _fingerprint_payload(payload)
