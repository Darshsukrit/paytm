"""Money — integer paise value object for financial correctness.

Never use float for monetary amounts. All amounts stored and transmitted
as integer paise (1 INR = 100 paise).
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Money:
    paise: int

    def __post_init__(self) -> None:
        if not isinstance(self.paise, int):
            raise TypeError("Money.paise must be int, got %s" % type(self.paise).__name__)
        if self.paise < 0:
            raise ValueError("Money.paise cannot be negative")

    @property
    def rupees(self) -> str:
        """Human-readable rupee representation (2 decimal places)."""
        return f"{self.paise // 100}.{self.paise % 100:02d}"

    def __add__(self, other: "Money") -> "Money":
        return Money(self.paise + other.paise)

    def __sub__(self, other: "Money") -> "Money":
        return Money(self.paise - other.paise)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        return self.paise == other.paise

    def __hash__(self) -> int:
        return hash(self.paise)
