"""Deterministic reconciliation engine — core financial decision engine.

This engine encapsulates all verification state transition logic. It is the
single source of truth for provider → state mapping. No AI model, OCR result,
or screenshot independently confirms a payment. A payment may be marked VERIFIED
only after authoritative provider evidence has been successfully validated and
reconciled through this engine.

Every decision emits a machine-readable TransitionReasonCode and a human-
explanation string for audit traceability. The engine is pure business logic
with no external dependencies — used by application services and enforced
at the database level via generated triggers from the state-matrix.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rakshak_verify.domain.entities.verification_request import VerificationRequest
from rakshak_verify.domain.services.reconciliation_rules import decide_verification_state
from rakshak_verify.domain.value_objects.verification_state import (
    TransitionReasonCode,
    VerificationState,
)

if TYPE_CHECKING:
    from rakshak_verify.domain.services.paytm_adapter_protocol import PaytmAdapterResult


class ReconciliationEngine:
    """Core reconciliation engine — deterministic state decision engine.

    Invariants:
    - AI confidence never overrides the decision.
    - Provider evidence is authoritative; never OCR or screenshots.
    - Every outcome emits a TransitionReasonCode for audit/reconciliation.
    - Timeout is never mapped to NOT_FOUND (per financial correctness rule).
    - Unknown provider status is never mapped to VERIFIED.
    """

    @staticmethod
    def reconcile(
        verification: VerificationRequest,
        provider_result: "PaytmAdapterResult",
    ) -> tuple[VerificationState, TransitionReasonCode]:
        """Reconcile a provider result against a verification request.

        Args:
            verification: The verification request entity (contains merchant,
                        order, amount, and current state).
            provider_result: The raw Paytm adapter result from querying order
                             status. Must have .state, .error_code, .error_message,
                             .provider_order_id, .raw_response populated.

        Returns:
            (new_state, reason_code) tuple. The reason code is guaranteed to
            be valid for the transition from verification.state -> new_state
            per _VALID_TRANSITION_REASONS.
        """
        # Extract provider data
        provider_state = provider_result.state
        provider_error_code = provider_result.error_code
        provider_error_message = provider_result.error_message

        # Extract request data
        amount_paise = verification.amount.paise
        merchant_id_on_request = verification.merchant_id
        order_id = verification.order_id

        # Extract provider metadata from result
        provider_order_id = getattr(provider_result, "provider_order_id", None)
        order_status_on_provider = getattr(provider_result, "order_status", None)

        # Build merchant info from provider if available
        merchant_id_on_provider = provider_order_id  # placeholder: derived from provider

        # Determine if we have valid provider evidence
        has_provider_evidence = (
            provider_result.raw_response is not None and provider_result.raw_response != ""
        )

        # Declare state + reason using pure decision rules
        new_state, reason_code = decide_verification_state(
            provider_state=provider_state,
            provider_error_code=provider_error_code,
            provider_error_message=provider_error_message,
            has_provider_evidence=has_provider_evidence,
            amount_paise=amount_paise,
            merchant_id_on_provider=merchant_id_on_provider,
            merchant_id_on_request=merchant_id_on_request,
            order_status_on_provider=order_status_on_provider,
            order_status_on_request=order_id,
        )

        # Validate the transition is legal per the state machine
        from rakshak_verify.domain.services.state_machine import StateMachine

        StateMachine.require_valid(
            verification.state, new_state, reason_code
        )  # raises InvalidStateTransition if illegal

        return new_state, reason_code

    @staticmethod
    def apply_transition(
        verification: VerificationRequest,
        provider_result: "PaytmAdapterResult",
    ) -> VerificationRequest:
        """Apply a reconciliation decision and transition the entity.

        This is a convenience method that:
        1. Calls reconcile() to get (new_state, reason_code)
        2. Calls verification.transition_to(new_state, reason_code)
        3. Persists provider_order_id and error info from the result
        4. Returns the updated verification entity

        Usage: engine.apply_transition(verification, paytm_result)
        """
        new_state, reason_code = ReconciliationEngine.reconcile(verification, provider_result)

        # Transition the entity (validates machine + reason)
        verification.transition_to(new_state, reason_code)

        # Persist provider-order and error information
        if provider_result.provider_order_id:
            verification.provider_order_id = provider_result.provider_order_id
        if provider_result.error_code:
            verification.error_code = provider_result.error_code
        if provider_result.error_message:
            verification.error_message = provider_result.error_message

        return verification
