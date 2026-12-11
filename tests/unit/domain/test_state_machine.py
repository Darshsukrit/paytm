"""Domain unit tests — VerificationState transitions.

Tests the 7-state verification state machine: all valid transitions,
invalid transitions, and terminal state behavior.
"""

import pytest

from rakshak_verify.domain.exceptions import InvalidStateTransition
from rakshak_verify.domain.services.state_machine import StateMachine
from rakshak_verify.domain.value_objects.verification_state import VerificationState


class TestVerificationStateTransitions:
    """Valid transitions from each state."""

    def test_pending_to_verified(self):
        assert VerificationState.is_valid_transition(
            VerificationState.PENDING, VerificationState.VERIFIED
        )

    def test_pending_to_mismatch(self):
        assert VerificationState.is_valid_transition(
            VerificationState.PENDING, VerificationState.MISMATCH
        )

    def test_pending_to_not_found(self):
        assert VerificationState.is_valid_transition(
            VerificationState.PENDING, VerificationState.NOT_FOUND
        )

    def test_pending_to_possible_duplicate(self):
        assert VerificationState.is_valid_transition(
            VerificationState.PENDING, VerificationState.POSSIBLE_DUPLICATE
        )

    def test_pending_to_unverifiable(self):
        assert VerificationState.is_valid_transition(
            VerificationState.PENDING, VerificationState.UNVERIFIABLE
        )

    def test_pending_to_provider_unavailable(self):
        assert VerificationState.is_valid_transition(
            VerificationState.PENDING, VerificationState.PROVIDER_UNAVAILABLE
        )

    def test_possible_duplicate_to_verified(self):
        assert VerificationState.is_valid_transition(
            VerificationState.POSSIBLE_DUPLICATE, VerificationState.VERIFIED
        )

    def test_possible_duplicate_to_mismatch(self):
        assert VerificationState.is_valid_transition(
            VerificationState.POSSIBLE_DUPLICATE, VerificationState.MISMATCH
        )

    def test_possible_duplicate_to_not_found(self):
        assert VerificationState.is_valid_transition(
            VerificationState.POSSIBLE_DUPLICATE, VerificationState.NOT_FOUND
        )

    def test_possible_duplicate_to_unverifiable(self):
        assert VerificationState.is_valid_transition(
            VerificationState.POSSIBLE_DUPLICATE, VerificationState.UNVERIFIABLE
        )

    def test_unverifiable_to_verified(self):
        assert VerificationState.is_valid_transition(
            VerificationState.UNVERIFIABLE, VerificationState.VERIFIED
        )

    def test_unverifiable_to_mismatch(self):
        assert VerificationState.is_valid_transition(
            VerificationState.UNVERIFIABLE, VerificationState.MISMATCH
        )

    def test_unverifiable_to_not_found(self):
        assert VerificationState.is_valid_transition(
            VerificationState.UNVERIFIABLE, VerificationState.NOT_FOUND
        )

    def test_provider_unavailable_to_pending(self):
        assert VerificationState.is_valid_transition(
            VerificationState.PROVIDER_UNAVAILABLE, VerificationState.PENDING
        )

    def test_provider_unavailable_to_verified(self):
        assert VerificationState.is_valid_transition(
            VerificationState.PROVIDER_UNAVAILABLE, VerificationState.VERIFIED
        )

    def test_provider_unavailable_to_mismatch(self):
        assert VerificationState.is_valid_transition(
            VerificationState.PROVIDER_UNAVAILABLE, VerificationState.MISMATCH
        )

    def test_provider_unavailable_to_not_found(self):
        assert VerificationState.is_valid_transition(
            VerificationState.PROVIDER_UNAVAILABLE, VerificationState.NOT_FOUND
        )

    def test_provider_unavailable_to_unverifiable(self):
        assert VerificationState.is_valid_transition(
            VerificationState.PROVIDER_UNAVAILABLE, VerificationState.UNVERIFIABLE
        )


class TestVerificationStateInvalidTransitions:
    """Invalid transitions must be rejected."""

    def test_terminal_states_have_no_outgoing(self):
        for terminal in [
            VerificationState.VERIFIED,
            VerificationState.MISMATCH,
            VerificationState.NOT_FOUND,
        ]:
            for target in VerificationState:
                assert not VerificationState.is_valid_transition(terminal, target), (
                    f"{terminal} should be terminal, but transition to {target} is allowed"
                )

    def test_verified_to_anything_invalid(self):
        assert not VerificationState.is_valid_transition(
            VerificationState.VERIFIED, VerificationState.PENDING
        )
        assert not VerificationState.is_valid_transition(
            VerificationState.VERIFIED, VerificationState.MISMATCH
        )

    def test_mismatch_to_anything_invalid(self):
        assert not VerificationState.is_valid_transition(
            VerificationState.MISMATCH, VerificationState.PENDING
        )
        assert not VerificationState.is_valid_transition(
            VerificationState.MISMATCH, VerificationState.VERIFIED
        )

    def test_not_found_to_anything_invalid(self):
        assert not VerificationState.is_valid_transition(
            VerificationState.NOT_FOUND, VerificationState.PENDING
        )
        assert not VerificationState.is_valid_transition(
            VerificationState.NOT_FOUND, VerificationState.VERIFIED
        )

    def test_possible_duplicate_to_pending_invalid(self):
        # POSSIBLE_DUPLICATE cannot go back to PENDING
        assert not VerificationState.is_valid_transition(
            VerificationState.POSSIBLE_DUPLICATE, VerificationState.PENDING
        )
        assert not VerificationState.is_valid_transition(
            VerificationState.POSSIBLE_DUPLICATE, VerificationState.PROVIDER_UNAVAILABLE
        )

    def test_unverifiable_to_pending_invalid(self):
        assert not VerificationState.is_valid_transition(
            VerificationState.UNVERIFIABLE, VerificationState.PENDING
        )
        assert not VerificationState.is_valid_transition(
            VerificationState.UNVERIFIABLE, VerificationState.PROVIDER_UNAVAILABLE
        )

    def test_provider_unavailable_to_provider_unavailable_invalid(self):
        assert not VerificationState.is_valid_transition(
            VerificationState.PROVIDER_UNAVAILABLE, VerificationState.PROVIDER_UNAVAILABLE
        )


class TestTerminalStates:
    """Terminal state classification."""

    def test_verified_is_terminal(self):
        assert VerificationState.is_terminal(VerificationState.VERIFIED)

    def test_mismatch_is_terminal(self):
        assert VerificationState.is_terminal(VerificationState.MISMATCH)

    def test_not_found_is_terminal(self):
        assert VerificationState.is_terminal(VerificationState.NOT_FOUND)

    def test_pending_is_not_terminal(self):
        assert not VerificationState.is_terminal(VerificationState.PENDING)

    def test_possible_duplicate_is_not_terminal(self):
        assert not VerificationState.is_terminal(VerificationState.POSSIBLE_DUPLICATE)

    def test_unverifiable_is_not_terminal(self):
        assert not VerificationState.is_terminal(VerificationState.UNVERIFIABLE)

    def test_provider_unavailable_is_not_terminal(self):
        assert not VerificationState.is_terminal(VerificationState.PROVIDER_UNAVAILABLE)


class TestStateMachine:
    """StateMachine service validation."""

    def test_require_valid_raises_on_invalid(self):
        with pytest.raises(InvalidStateTransition) as exc:
            StateMachine.require_valid(VerificationState.VERIFIED, VerificationState.PENDING)
        assert "VERIFIED" in str(exc.value)
        assert "PENDING" in str(exc.value)

    def test_require_valid_passes_on_valid(self):
        # Should not raise
        StateMachine.require_valid(VerificationState.PENDING, VerificationState.VERIFIED)

    def test_allowed_transitions_count(self):
        rules = StateMachine.allowed_transitions()
        # PENDING -> 6 targets
        # POSSIBLE_DUPLICATE -> 4 targets
        # UNVERIFIABLE -> 3 targets
        # PROVIDER_UNAVAILABLE -> 5 targets
        # Total = 18
        assert len(rules) == 18

    def test_terminal_states(self):
        terminals = StateMachine.terminal_states()
        assert VerificationState.VERIFIED in terminals
        assert VerificationState.MISMATCH in terminals
        assert VerificationState.NOT_FOUND in terminals
        assert len(terminals) == 3
