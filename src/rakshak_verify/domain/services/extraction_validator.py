"""Extraction validator — strict validation for AI/OCR extraction output.

Validates extraction claims against the contract schema without ever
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

import json
import re
from datetime import datetime
from typing import Optional

from pydantic import ValidationError

from rakshak_verify.api.schemas.ai_extraction import (
    ExtractionClaim,
    ExtractionResult,
    GeminiRawExtractionSchema,
    MalformedExtractionError,
)

# Reject control characters or suspicious instruction-like strings
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
_UTR_SAFE_RE = re.compile(r"^[A-Za-z0-9._/-]{4,128}$")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_HUMAN_TS_RE = re.compile(
    r"^\d{1,4}[-/ ][A-Za-z0-9]{2,9}[-/ ]\d{2,4}([ ,T]+\d{1,2}:\d{2}(:\d{2})?(\s?(AM|PM|IST|UTC|Z|[+-]\d{2}:?\d{2}))?)?$",
    re.IGNORECASE,
)


class ExtractionValidator:
    """Validates AI/OCR extraction output against the extraction contract."""

    MINIMUM_REQUIRED_FIELDS = {"utr_reference", "amount_in_paise"}

    @staticmethod
    def parse_and_validate_raw_json(
        raw_text: str,
        evidence_id: str,
        model_name: str,
        provider_id: str = "gemini",
    ) -> tuple[ExtractionResult, bool]:
        """Parse raw JSON text from Gemini, enforce strict schema, and return (ExtractionResult, is_complete).

        Raises MalformedExtractionError on:
        - Empty response
        - Invalid JSON
        - Non-object JSON
        - Unexpected fields (extra="forbid")
        - Invalid field types / negative amounts / malformed UTR or timestamp
        """
        if not raw_text or not raw_text.strip():
            raise MalformedExtractionError(
                claim=ExtractionClaim(evidence_id=evidence_id),
                raw_output={},
                reason="empty model response",
            )

        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise MalformedExtractionError(
                claim=ExtractionClaim(evidence_id=evidence_id),
                raw_output={"raw_text": raw_text[:200]},
                reason=f"malformed JSON: {exc.msg}",
            ) from exc

        if not isinstance(parsed, dict):
            raise MalformedExtractionError(
                claim=ExtractionClaim(evidence_id=evidence_id),
                raw_output={"raw_type": type(parsed).__name__},
                reason="model output JSON must be an object",
            )

        try:
            strict_model = GeminiRawExtractionSchema.model_validate(parsed)
        except ValidationError as exc:
            raise MalformedExtractionError(
                claim=ExtractionClaim(evidence_id=evidence_id),
                raw_output=parsed,
                reason=f"schema validation failed: {exc.errors()[0].get('msg', 'invalid schema')}",
            ) from exc

        # Validate UTR format if present
        utr = strict_model.utr_reference
        if utr is not None:
            if _CONTROL_CHAR_RE.search(utr) or not _UTR_SAFE_RE.match(utr):
                raise MalformedExtractionError(
                    claim=ExtractionClaim(evidence_id=evidence_id),
                    raw_output=parsed,
                    reason="invalid utr_reference format",
                )

        # Validate currency if present
        currency = strict_model.currency
        if currency is not None and not _CURRENCY_RE.match(currency):
            raise MalformedExtractionError(
                claim=ExtractionClaim(evidence_id=evidence_id),
                raw_output=parsed,
                reason="invalid currency code",
            )

        # Validate timestamp if present (ISO-8601 or unambiguous human receipt format; never invent timezone)
        ts = strict_model.displayed_timestamp
        if ts is not None:
            if _CONTROL_CHAR_RE.search(ts) or not ExtractionValidator.is_valid_timestamp_text(ts):
                raise MalformedExtractionError(
                    claim=ExtractionClaim(evidence_id=evidence_id),
                    raw_output=parsed,
                    reason="invalid displayed_timestamp format",
                )

        # Sanitize beneficiary text
        beneficiary = strict_model.beneficiary_name
        if beneficiary is not None and _CONTROL_CHAR_RE.search(beneficiary):
            raise MalformedExtractionError(
                claim=ExtractionClaim(evidence_id=evidence_id),
                raw_output=parsed,
                reason="invalid characters in beneficiary_name",
            )

        claim = ExtractionClaim(
            utr_reference=utr,
            amount=strict_model.amount,
            amount_in_paise=strict_model.amount_in_paise,
            currency=currency,
            displayed_timestamp=ts,
            beneficiary_name=beneficiary,
            model_name=model_name,
            provider_id=provider_id,
            evidence_id=evidence_id,
        )

        is_complete = claim.validate()
        result = ExtractionResult(
            claim=claim,
            raw_output=parsed,
            extraction_source=provider_id,
            model_name=model_name,
        )
        return result, is_complete

    @staticmethod
    def is_valid_timestamp_text(value: str) -> bool:
        """Accept valid ISO-8601 or common receipt date/time strings without inventing timezones."""
        candidate = value.strip()
        if not candidate:
            return False
        try:
            datetime.fromisoformat(candidate.replace("Z", "+00:00"))
            return True
        except ValueError:
            return bool(_HUMAN_TS_RE.match(candidate))

    @staticmethod
    def validate_claim(claim: ExtractionClaim) -> tuple[bool, Optional[str]]:
        """Validate an extraction claim.

        Returns (is_valid, error_reason) tuple.
        Note: is_valid=True does NOT mean the payment is verified.
        """
        has_utr = claim.utr_reference is not None and claim.utr_reference.strip() != ""
        has_amount = (
            claim.amount_in_paise is not None
            and not isinstance(claim.amount_in_paise, bool)
            and claim.amount_in_paise >= 0
        )

        if has_utr or has_amount:
            return True, None
        return False, "claim has no meaningful fields (utr_reference or amount_in_paise)"

    @staticmethod
    def validate_extraction_result(result: ExtractionResult) -> tuple[bool, Optional[str]]:
        """Validate an extraction result."""
        return ExtractionValidator.validate_claim(result.claim)

    @staticmethod
    def handle_malformed_output(raw_output: dict[str, object]) -> MalformedExtractionError:
        """Handle AI/OCR output that cannot be parsed into an ExtractionClaim."""
        claim = ExtractionClaim()
        reason_parts = []

        if not raw_output.get("utr_reference") and not raw_output.get("amount"):
            reason_parts.append("missing utr_reference and amount")

        conf = raw_output.get("confidence", 1.0)
        if isinstance(conf, (int, float)) and conf > 0.8 and not raw_output.get("utr_reference"):
            reason_parts.append(
                "high confidence (>0.8) but missing utr_reference — "
                "do not override VERIFIED based on confidence alone"
            )

        reason = "; ".join(reason_parts) or "unparseable AI/OCR output"
        return MalformedExtractionError(claim=claim, raw_output=raw_output, reason=reason)
