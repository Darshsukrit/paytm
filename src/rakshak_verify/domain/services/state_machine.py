"""Domain state machine service — validates verification state transitions.

Pure business logic with no external dependencies. Used by application
services and by the database BEFORE UPDATE trigger (generated from this
matrix) to enforce legal transitions at both layers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet, Optional

from rakshak_verify.domain.exceptions import InvalidStateTransition
from rakshak_verify.domain.value_objects.verification_state import (
    _ALLOWED_TRANSITIONS,
    _TERMINAL_STATES,
    TransitionReasonCode,
    VerificationState,
    get_valid_transition_reasons,
    is_valid_transition_reason,
)


@dataclass(frozen=True, slots=True)
class TransitionRule:
    """A single allowed state transition rule."""

    from_state: VerificationState
    to_state: VerificationState
    valid_reasons: FrozenSet[TransitionReasonCode]


class StateMachine:
    """Encapsulates the 7-state verification state machine.

    Transitions:
      PENDING -> {VERIFIED, MISMATCH, NOT_FOUND, POSSIBLE_DUPLICATE,
                  UNVERIFIABLE, PROVIDER_UNAVAILABLE}
      POSSIBLE_DUPLICATE -> {VERIFIED, MISMATCH, NOT_FOUND, UNVERIFIABLE}
      UNVERIFIABLE -> {VERIFIED, MISMATCH, NOT_FOUND}
      PROVIDER_UNAVAILABLE -> {PENDING, VERIFIED, MISMATCH, NOT_FOUND,
                              UNVERIFIABLE}
      VERIFIED, MISMATCH, NOT_FOUND -> {} (terminal)
    """

    @classmethod
    def terminal_states(cls) -> FrozenSet[VerificationState]:
        return _TERMINAL_STATES

    @classmethod
    def allowed_transitions(cls) -> FrozenSet[TransitionRule]:
        rules: set[TransitionRule] = set()
        for current, targets in _ALLOWED_TRANSITIONS.items():
            for target in targets:
                rules.add(
                    TransitionRule(
                        from_state=current,
                        to_state=target,
                        valid_reasons=get_valid_transition_reasons(current, target),
                    )
                )
        return frozenset(rules)

    @classmethod
    def is_valid(cls, current: VerificationState, target: VerificationState) -> bool:
        return VerificationState.is_valid_transition(current, target)

    @classmethod
    def require_valid(
        cls,
        current: VerificationState,
        target: VerificationState,
        reason: Optional[TransitionReasonCode] = None,
    ) -> None:
        """Raise InvalidStateTransition if the transition is not allowed."""
        if not cls.is_valid(current, target):
            raise InvalidStateTransition(current.value, target.value)
        if reason is not None and not is_valid_transition_reason(current, target, reason):
            raise InvalidStateTransition(
                f"{current.value} -> {target.value} with reason {reason.value}"
            )


# Alias for application layer import compatibility
require_valid_transition = StateMachine.require_valid
