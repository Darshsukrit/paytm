"""IdempotencyKey — unique key for idempotent verification requests.

16-64 characters, alphanumeric with underscores and hyphens.
"""

import re
from dataclasses import dataclass

_IDEMPOTENCY_KEY_RE = re.compile(r"^[a-zA-Z0-9_-]{16,64}$")


@dataclass(frozen=True, slots=True)
class IdempotencyKey:
    key: str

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
