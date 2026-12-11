"""Domain unit tests — VerificationRequest entity state transitions.

Tests that the entity enforces state transitions via the state machine.
"""

import pytest

from rakshak_verify.domain.entities.verification_request import VerificationRequest
from rakshak_verify.domain.exceptions import InvalidStateTransition
from rakshak_verify.domain.value_objects.idempotency_key import IdempotencyKey
from rakshak_verify.domain.value_objects.money import Money
from rakshak_verify.domain.value_objects.verification_state import VerificationState


def _make_request() -> VerificationRequest:
    return VerificationRequest.create(
        merchant_id="merchant_1",
        order_id="order_123",
        amount=Money(paise=1000),
        idempotency_key=IdempotencyKey("key-1234567890123456"),
    )


class TestVerificationRequestCreation:
    def test_create_pending(self):
        req = _make_request()
        assert req.state == VerificationState.PENDING
        assert req.merchant_id == "merchant_1"
        assert req.order_id == "order_123"
        assert req.amount.paise == 1000
        assert req.version == 0
        assert req.is_terminal() is False

    def test_create_with_callback_url(self):
        req = VerificationRequest.create(
            merchant_id="merchant_1",
            order_id="order_123",
            amount=Money(paise=1000),
            idempotency_key=IdempotencyKey("key-1234567890123456"),
            callback_url="https://example.com/callback",
        )
        assert req.callback_url == "https://example.com/callback"


class TestVerificationRequestTransitions:
    def test_pending_to_verified(self):
        req = _make_request()
        req.mark_verified()
        assert req.state == VerificationState.VERIFIED
        assert req.version == 1
        assert req.is_terminal() is True

    def test_pending_to_mismatch(self):
        req = _make_request()
        req.mark_mismatch()
        assert req.state == VerificationState.MISMATCH

    def test_pending_to_not_found(self):
        req = _make_request()
        req.mark_not_found()
        assert req.state == VerificationState.NOT_FOUND

    def test_pending_to_possible_duplicate(self):
        req = _make_request()
        req.mark_possible_duplicate()
        assert req.state == VerificationState.POSSIBLE_DUPLICATE

    def test_pending_to_unverifiable(self):
        req = _make_request()
        req.mark_unverifiable()
        assert req.state == VerificationState.UNVERIFIABLE

    def test_pending_to_provider_unavailable(self):
        req = _make_request()
        req.mark_provider_unavailable()
        assert req.state == VerificationState.PROVIDER_UNAVAILABLE

    def test_transition_to_terminal_then_transition_raises(self):
        req = _make_request()
        req.mark_verified()
        with pytest.raises(InvalidStateTransition):
            req.mark_mismatch()

    def test_transition_to_pending_raises_from_terminal(self):
        req = _make_request()
        req.mark_verified()
        with pytest.raises(InvalidStateTransition):
            req.transition_to(VerificationState.PENDING)

    def test_version_increments_on_transition(self):
        req = _make_request()
        initial_version = req.version
        req.mark_verified()
        assert req.version == initial_version + 1
        req2 = _make_request()
        req2.mark_mismatch()
        assert req2.version == initial_version + 1

    def test_possible_duplicate_to_verified(self):
        req = _make_request()
        req.mark_possible_duplicate()
        assert req.state == VerificationState.POSSIBLE_DUPLICATE
        req.mark_verified()
        assert req.state == VerificationState.VERIFIED

    def test_provider_unavailable_to_pending(self):
        req = _make_request()
        req.mark_provider_unavailable()
        assert req.state == VerificationState.PROVIDER_UNAVAILABLE
        req.transition_to(VerificationState.PENDING)
        assert req.state == VerificationState.PENDING
