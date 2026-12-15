"""Deterministic decisions from authenticated provider results; AI is untrusted."""

from rakshak_verify.domain.entities.verification_request import VerificationRequest
from rakshak_verify.domain.services.paytm_adapter_protocol import PaytmAdapterResult
from rakshak_verify.domain.value_objects.verification_state import (
    TransitionReasonCode as Reason,
)
from rakshak_verify.domain.value_objects.verification_state import (
    VerificationState as State,
)


class ReconciliationEngine:
    @staticmethod
    def reconcile(
        verification: VerificationRequest, provider_result: PaytmAdapterResult
    ) -> tuple[State, Reason]:
        result = provider_result
        if result.state == State.PROVIDER_UNAVAILABLE:
            reasons = {
                "PROVIDER_TIMEOUT": Reason.PROVIDER_TIMEOUT,
                "PROVIDER_CIRCUIT_OPEN": Reason.PROVIDER_CIRCUIT_OPEN,
                "CREDENTIALS_NOT_CONFIGURED": Reason.CREDENTIALS_NOT_CONFIGURED,
            }
            decision = (
                State.PROVIDER_UNAVAILABLE,
                reasons.get(result.error_code or "", Reason.PROVIDER_UNREACHABLE),
            )
        elif not result.raw_response or result.state == State.UNVERIFIABLE:
            reason = {
                "CHECKSUM_VALIDATION_FAILED": Reason.CHECKSUM_VALIDATION_FAILED,
                "PROVIDER_RESPONSE_MALFORMED": Reason.PROVIDER_RESPONSE_MALFORMED,
            }.get(result.error_code or "", Reason.INSUFFICIENT_EVIDENCE)
            decision = (State.UNVERIFIABLE, reason)
        elif result.order_id != verification.order_id:
            decision = (State.MISMATCH, Reason.STATUS_MISMATCH)
        elif result.state == State.VERIFIED:
            if result.amount_paise is None or not result.provider_order_id:
                decision = (State.UNVERIFIABLE, Reason.INSUFFICIENT_EVIDENCE)
            elif result.amount_paise != verification.amount.paise:
                decision = (State.MISMATCH, Reason.AMOUNT_MISMATCH)
            else:
                decision = (State.VERIFIED, Reason.PROVIDER_CONFIRMED_SUCCESS)
        elif result.state == State.NOT_FOUND:
            decision = (State.NOT_FOUND, Reason.PROVIDER_NO_RECORD)
        elif result.state == State.MISMATCH:
            reason = {
                "AMOUNT_MISMATCH": Reason.AMOUNT_MISMATCH,
                "MERCHANT_MISMATCH": Reason.MERCHANT_MISMATCH,
                "REFUND_DETECTED": Reason.REFUND_DETECTED,
            }.get(result.error_code or "", Reason.STATUS_MISMATCH)
            decision = (State.MISMATCH, reason)
        elif result.state == State.PENDING:
            decision = (
                State.PENDING,
                Reason.RETRY_AFTER_UNAVAILABLE
                if verification.state == State.PROVIDER_UNAVAILABLE
                else Reason.PROVIDER_REPORTED_PENDING,
            )
        else:
            decision = (State.UNVERIFIABLE, Reason.UNKNOWN_PROVIDER_STATUS)
        target, reason = decision
        if target != verification.state and not State.is_valid_transition(
            verification.state, target
        ):
            # A retry with no stronger evidence preserves the current state.
            return verification.state, reason
        return decision

    @staticmethod
    def compare_claims(claims: dict[str, object], result: PaytmAdapterResult) -> dict[str, object]:
        """Record comparisons only; OCR cannot promote or override payment state."""
        amount = claims.get("amount_in_paise")
        return {
            "untrusted": True,
            "amount_matches_provider": (
                amount == result.amount_paise
                if type(amount) is int and result.amount_paise is not None
                else None
            ),
        }

    @staticmethod
    def apply_transition(
        verification: VerificationRequest, provider_result: PaytmAdapterResult
    ) -> VerificationRequest:
        state, reason = ReconciliationEngine.reconcile(verification, provider_result)
        if state != verification.state:
            verification.transition_to(state, reason)
        verification.provider_order_id = provider_result.provider_order_id
        verification.error_code = provider_result.error_code
        verification.error_message = provider_result.error_message
        return verification
