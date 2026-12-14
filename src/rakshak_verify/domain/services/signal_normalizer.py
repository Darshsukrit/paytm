"""Signal normalizer — converts diverse signal sources into consistent
TrustSignal objects for orchestration by the decision engine.

Responsibilities:
- Normalize AI/OCR extraction output into TrustSignal
- Normalize provider result into TrustSignal
- Normalize manual entry into TrustSignal
- Normalize webhook event into TrustSignal
- Strip unreliable fields, promote reliable ones
- Preserve provenance at all times
- Never promote a signal to VERIFIED status — that is the decision
  orchestrator's job, after coordination across all signals

Never use a normalized signal's value to independently confirm a payment.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from rakshak_verify.api.schemas.ai_extraction import ExtractionResult
from rakshak_verify.domain.value_objects.trust_signal import (
    SignalSource,
    SignalType,
    SignalValidationStatus,
    TrustSignal,
)

if TYPE_CHECKING:
    from rakshak_verify.domain.services.paytm_adapter_protocol import PaytmAdapterResult


class SignalNormalizer:
    """Normalizes diverse signal sources into TrustSignal objects."""

    # Minimum confidence threshold below which signals are marked pending
    MINIMUM_CONFIDENCE = 0.3

    @staticmethod
    def from_ai_extraction(
        extraction_result: ExtractionResult,
        evidence_id: str,
    ) -> TrustSignal:
        """Normalize an AI/OCR extraction result into a TrustSignal.

        Args:
            extraction_result: The extraction result from AI/OCR processing
            evidence_id: The evidence record ID this signal associates with

        Returns:
            A TrustSignal with PENDING validation status (awaiting orchestration)
        """
        claim = extraction_result.claim

        # Map claim fields to signal types
        signals: list[tuple[SignalType, Optional[str]]] = []

        if claim.utr_reference is not None and claim.utr_reference.strip() != "":
            signals.append((SignalType.UTR, claim.utr_reference))

        if claim.amount_in_paise is not None:
            signals.append((SignalType.AMOUNT, str(claim.amount_in_paise)))

        if claim.displayed_timestamp is not None:
            signals.append((SignalType.TIMESTAMP, claim.displayed_timestamp))

        if claim.beneficiary_name is not None:
            signals.append((SignalType.BENEFICIARY, claim.beneficiary_name))

        # Build provenance from extraction result
        provenance = {
            "model_name": extraction_result.model_name,
            "extraction_source": extraction_result.extraction_source,
            "extraction_timestamp": extraction_result.extraction_timestamp,
            "raw_output_size": len(extraction_result.raw_output or {}),
        }

        # Add each mapped signal as separate TrustSignal entries
        # (the collection handles multiple signals per verification)
        result_signals: list[TrustSignal] = []
        for sig_type, sig_value in signals:
            s = TrustSignal(
                source=SignalSource.AI_EXTRACTION,
                signal_type=sig_type,
                associated_entity=evidence_id,
                provenance={**provenance, "original_value": sig_value},
                evidence_reference=evidence_id,
                validation_status=SignalValidationStatus.PENDING,
                numeric_value=SignalNormalizer._extract_numeric(sig_type, sig_value),
                string_value=sig_value,
            )
            result_signals.append(s)

        return result_signals[0] if result_signals else _empty_signal(evidence_id)

    @staticmethod
    def from_provider_result(
        provider_result: "PaytmAdapterResult",
        evidence_id: str,
    ) -> TrustSignal:
        """Normalize a Paytm adapter result into a TrustSignal.

        Args:
            provider_result: The PaytmAdapterResult from querying order status
            evidence_id: The evidence record ID this signal associates with

        Returns:
            A TrustSignal with validation status based on provider result
        """
        from rakshak_verify.domain.value_objects.verification_state import VerificationState

        # Map provider state to signal types
        signals: list[TrustSignal] = []

        state = provider_result.state

        # Always create an AMOUNT signal if we have the amount
        amount = provider_result.amount_paise
        if amount is not None and amount > 0:
            signals.append(
                TrustSignal(
                    source=SignalSource.PROVIDER_RESULT,
                    signal_type=SignalType.AMOUNT,
                    associated_entity=evidence_id,
                    numeric_value=float(amount),
                    string_value=f"₹{amount / 100:.2f}",
                    evidence_reference=evidence_id,
                    validation_status=SignalValidationStatus.VALID,
                    provenance={
                        "provider": "paytm",
                        "provider_order_id": provider_result.provider_order_id,
                        "error_code": provider_result.error_code,
                        "raw_response": provider_result.raw_response[:100]
                        if provider_result.raw_response
                        else None,
                    },
                )
            )

        # Create a STATUS signal
        status_signal = TrustSignal(
            source=SignalSource.PROVIDER_RESULT,
            signal_type=SignalType.STATUS,
            associated_entity=evidence_id,
            string_value=state.value if isinstance(state, VerificationState) else str(state),
            evidence_reference=evidence_id,
            validation_status=(
                SignalValidationStatus.VALID
                if state != VerificationState.UNVERIFIABLE
                else SignalValidationStatus.PENDING
            ),
            provenance={
                "provider": "paytm",
                "provider_state": state.value
                if isinstance(state, VerificationState)
                else str(state),
            },
        )
        signals.append(status_signal)

        # Return the most relevant signal (status or the first amount signal)
        return signals[0] if signals else _empty_signal(evidence_id)

    @staticmethod
    def from_manual_entry(
        field_name: str,
        field_value: str,
        evidence_id: str,
    ) -> TrustSignal:
        """Normalize a manual entry into a TrustSignal.

        Args:
            field_name: The name of the field being entered (e.g., "amount",
                "utr")
            field_value: The value entered by the user
            evidence_id: The evidence record ID this signal associates with

        Returns:
            A TrustSignal with PENDING validation status
        """
        sig_type_map = {
            "amount": SignalType.AMOUNT,
            "utr": SignalType.UTR,
            "beneficiary": SignalType.BENEFICIARY,
            "status": SignalType.STATUS,
        }

        sig_type = sig_type_map.get(field_name, SignalType.AMOUNT)

        # Try to parse numeric value if it's an amount
        numeric_value: Optional[float] = None
        if sig_type == SignalType.AMOUNT:
            try:
                numeric_value = float(field_value.replace("₹", "").replace(",", "").strip())
            except (ValueError, TypeError):
                numeric_value = None

        signal = TrustSignal(
            source=SignalSource.MANUAL_ENTRY,
            signal_type=sig_type,
            associated_entity=evidence_id,
            string_value=field_value,
            numeric_value=numeric_value,
            evidence_reference=evidence_id,
            validation_status=SignalValidationStatus.PENDING,
            provenance={
                "entry_method": "manual",
                "entered_by": "user",
                "field_name": field_name,
            },
        )

        return signal

    @staticmethod
    def from_webhook_event(
        provider_state: str,
        provider_error_code: Optional[str],
        evidence_id: str,
    ) -> TrustSignal:
        """Normalize a webhook event into a TrustSignal.

        Args:
            provider_state: The provider's reported state string
            provider_error_code: Optional error code from the provider
            evidence_id: The evidence record ID this signal associates with

        Returns:
            A TrustSignal with validation status based on the webhook data
        """
        from rakshak_verify.domain.value_objects.verification_state import (
            VerificationState,
        )

        # Try to parse the provider state
        try:
            state = VerificationState(provider_state)
        except ValueError:
            state = VerificationState.UNVERIFIABLE

        signal = TrustSignal(
            source=SignalSource.WEBHOOK_EVENT,
            signal_type=SignalType.STATUS,
            associated_entity=evidence_id,
            string_value=provider_state,
            evidence_reference=evidence_id,
            validation_status=(
                SignalValidationStatus.VALID
                if state != VerificationState.UNVERIFIABLE
                else SignalValidationStatus.PENDING
            ),
            numeric_value=None,
            provenance={
                "provider": "webhook",
                "event_error_code": provider_error_code,
                "webhook_timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

        return signal

    @staticmethod
    def _extract_numeric(sig_type: SignalType, value: Optional[str]) -> Optional[float]:
        """Extract a numeric value from a signal string value."""
        if value is None:
            return None

        try:
            if sig_type == SignalType.AMOUNT:
                # Remove currency symbols, commas, spaces
                cleaned = value.replace("₹", "").replace(",", "").strip()
                return float(cleaned)
            elif sig_type == SignalType.UTR:
                # UTR numbers are strings, return None for numeric
                return None
            return float(value)
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _empty_signal(evidence_id: str) -> TrustSignal:
        """Return an empty/pseudo signal when no signals can be generated."""
        return TrustSignal(
            source=SignalSource.AI_EXTRACTION,
            signal_type=SignalType.AMOUNT,
            associated_entity=evidence_id,
            numeric_value=0.0,
            string_value="",
            evidence_reference=evidence_id,
            validation_status=SignalValidationStatus.PENDING,
            provenance={"note": "no extractable signals from source"},
        )


def _empty_signal(evidence_id: str) -> TrustSignal:
    """Return an empty/pseudo signal when no signals can be generated."""
    return TrustSignal(
        source=SignalSource.AI_EXTRACTION,
        signal_type=SignalType.AMOUNT,
        associated_entity=evidence_id,
        numeric_value=0.0,
        string_value="",
        evidence_reference=evidence_id,
        validation_status=SignalValidationStatus.PENDING,
        provenance={"note": "no extractable signals from source"},
    )
