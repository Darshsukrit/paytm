"""Deterministic reconciliation rules for verification state decisions.

All rules are machine-readable with explicit reason codes. AI/OCR confidence
never overrides these rules. Every outcome produces a transition reason code
and human-readable explanation for audit traceability.
"""

from __future__ import annotations

from rakshak_verify.domain.value_objects.verification_state import (
    TransitionReasonCode,
    VerificationState,
)


def decide_verification_state(
    provider_state: VerificationState,
    provider_error_code: str | None,
    provider_error_message: str | None,
    has_provider_evidence: bool,
    amount_paise: int,
    merchant_id_on_provider: str | None,
    merchant_id_on_request: str,
    order_status_on_provider: str | None,
    order_status_on_request: str | None,
) -> tuple[VerificationState, TransitionReasonCode]:
    """Deterministically decide the verification state and reason code.

    Rules are ordered by formality: terminal states first, then conflict
    detection, then provider availability, then defaults.

    Returns (state, reason_code) tuple.
    """
    # ── NOT_FOUND: provider confirms no record ──────────────────────────────
    if provider_state == VerificationState.NOT_FOUND:
        return VerificationState.NOT_FOUND, TransitionReasonCode.PROVIDER_NO_RECORD

    # ── PROVIDER_UNAVAILABLE: circuit open / timeout / no credentials ──────
    if not has_provider_evidence:
        if provider_error_code == "CIRCUIT_BREAKER_OPEN":
            return (
                VerificationState.PROVIDER_UNAVAILABLE,
                TransitionReasonCode.PROVIDER_CIRCUIT_OPEN,
            )
        if provider_error_code == "TIMEOUT" or (
            provider_error_message and "timed out" in provider_error_message.lower()
        ):
            return VerificationState.PROVIDER_UNAVAILABLE, TransitionReasonCode.PROVIDER_TIMEOUT
        if provider_error_code == "CREDENTIALS_MISSING":
            return (
                VerificationState.PROVIDER_UNAVAILABLE,
                TransitionReasonCode.CREDENTIALS_NOT_CONFIGURED,
            )
        return VerificationState.PROVIDER_UNAVAILABLE, TransitionReasonCode.PROVIDER_UNREACHABLE

    # ── MISMATCH: reliable provider data conflicts with request details ─────
    if provider_state == VerificationState.MISMATCH:
        if provider_error_code == "AMOUNT_MISMATCH":
            return VerificationState.MISMATCH, TransitionReasonCode.AMOUNT_MISMATCH
        if provider_error_code == "MERCHANT_MISMATCH":
            return VerificationState.MISMATCH, TransitionReasonCode.MERCHANT_MISMATCH
        if provider_error_code == "STATUS_MISMATCH":
            return VerificationState.MISMATCH, TransitionReasonCode.STATUS_MISMATCH
        if provider_error_code == "REFUND_DETECTED":
            return VerificationState.MISMATCH, TransitionReasonCode.REFUND_DETECTED
        # Fallback: any MISMATCH from provider
        return VerificationState.MISMATCH, TransitionReasonCode.STATUS_MISMATCH

    # ── POSSIBLE_DUPLICATE: provider reference matches existing verification ─
    if order_status_on_provider == merchant_id_on_request and merchant_id_on_provider:
        return (
            VerificationState.POSSIBLE_DUPLICATE,
            TransitionReasonCode.DUPLICATE_PROVIDER_REFERENCE,
        )

    # ── VERIFIED: provider confirms payment success ────────────────────────
    if provider_state == VerificationState.VERIFIED:
        return VerificationState.VERIFIED, TransitionReasonCode.PROVIDER_CONFIRMED_SUCCESS

    # ── UNVERIFIABLE: inconsistent or insufficient evidence ─────────────────
    if not has_provider_evidence and provider_state != VerificationState.PENDING:
        return VerificationState.UNVERIFIABLE, TransitionReasonCode.INSUFFICIENT_EVIDENCE

    # ── PENDING: provider reports unresolved state ─────────────────────────
    if provider_state == VerificationState.PENDING:
        return VerificationState.PENDING, TransitionReasonCode.PROVIDER_REPORTED_PENDING

    # ── Fallback: unknown status treated as unverifiable ────────────────────
    return VerificationState.UNVERIFIABLE, TransitionReasonCode.UNKNOWN_PROVIDER_STATUS
