"""Extraction validator — strict validation for AI/OCR extraction output.

Validates extraction claims against the contraction schema without ever
allowing the AI to confirm, assign, or override VERIFIED status.

Core principles:
- AI confidence never overrides deterministic decision
- Missing/empty fields do NOT trigger VERIFIED
- Malformed output produces validation error, not silent fallback
- OCR failure ≠ evidence disappearance — evidence remains in prior state
- Every claim is associated with original evidence and goes through
  deterministic reconciliation
- All extractions are informational only; state decisions come from
  the reconciliation engine + provider results
"""

from __future__ import annotations

from typing import Optional

from rakshak_verify.api.schemas.ai_extraction import (
    ExtractionClaim,
    ExtractionResult,
    MalformedExtractionError,
)


class ExtractionValidator:
    """Validates AI/OCR extraction output against the extraction contract."""

    # Minimum acceptable fields for a claim to be considered "present"
    # (but passing validation does NOT mean verified)
    MINIMUM_REQUIRED_FIELDS = {"utr_reference", "amount_in_paise"}

    @staticmethod
    def validate_claim(claim: ExtractionClaim) -> tuple[bool, Optional[str]]:
        """Validate an extraction claim.

        Returns (is_valid, error_reason) tuple.
        - is_valid=True: claim has at minimum utr_reference or amount_in_paise
        - is_valid=False: claim is missing all meaningful fields

        Note: is_valid=True does NOT mean the payment is verified. It only
        means the claim has enough structure to be routed to reconciliation.
        """
        has_utr = claim.utr_reference is not None and claim.utr_reference.strip() != ""
        has_amount = claim.amount_in_paise is not None and claim.amount_in_paise >= 0

        if has_utr or has_amount:
            return True, None
        else:
            return False, "claim has no meaningful fields (utr_reference or amount_in_paise)"

    @staticmethod
    def validate_extraction_result(result: ExtractionResult) -> tuple[bool, Optional[str]]:
        """Validate an extraction result.

        Returns (is_valid, error_reason) tuple.
        """
        claim_valid, reason = ExtractionValidator.validate_claim(result.claim)
        if not claim_valid:
            return False, reason

        # Additional: check that evidence_id is set if we're routing
        # (this is a soft check — missing evidence_id doesn't invalidate,
        #  but means the claim can't be properly associated)
        if result.claim.evidence_id is None:
            # This is a warning, not a rejection — the claim can still be
            # valid but should be associated with evidence if possible
            pass

        return True, None

    @staticmethod
    def handle_malformed_output(raw_output: dict) -> MalformedExtractionError:
        """Handle AI/OCR output that cannot be parsed into an ExtractionClaim.

        Raises MalformedExtractionError — the caller must NOT silently fallback
        to using the malformed output as evidence. The verification remains in
        its prior state.

        The error contains the original raw output and a human-readable reason.
        """
        claim = ExtractionClaim()
        # Try to extract some fields from raw output for the error message
        reason_parts = []

        if not raw_output.get("utr_reference") and not raw_output.get("amount"):
            reason_parts.append("missing utr_reference and amount")

        if raw_output.get("confidence", 1.0) > 0.8 and not raw_output.get("utr_reference"):
            reason_parts.append(
                "high confidence (>0.8) but missing utr_reference — "
                "do not override VERIFIED based on confidence alone"
            )

        reason = "; ".join(reason_parts) or "unparseable AI/OCR output"
        return MalformedExtractionError(claim=claim, raw_output=raw_output, reason=reason)
