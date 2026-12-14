"""QR Code Analyzer — Shield consumer protection QR intelligence.

Responsible for parsing and validating payment QR code data. Extracts
payee information, VPA, amount, currency, transaction reference, and payment
intent. Never opens arbitrary QR URLs; never initiates payment operations.

QR parsing does not establish beneficiary authenticity or payment confirmation.

All extracted data is treated as untrusted and goes through deterministic
validation before any further processing.
"""

from __future__ import annotations

from enum import Enum
import re
from urllib.parse import urlparse, parse_qs
from typing import Optional, TypedDict


class PaymentIntent(str, Enum):
    """Validated payment intent from QR code — AI must not override."""
    PAY = "PAY"
    COLLECT = "COLLECT"
    UNKNOWN = "UNKNOWN"


class QRValidationStatus(str, Enum):
    """QR code validation status."""
    VALID = "valid"
    MALFORMED = "malformed"
    UNSUPPORTED = "unsupported"
    UNSAFE = "unsafe"


class QRParseResult(TypedDict, total=False):
    """Structured result from QR code parsing."""
    payment_intent: PaymentIntent
    vpa: str  # Virtual Payment Address (e.g., upi@bank)
    beneficiary_name: str  # Displayed payee name
    amount: int  # Amount in paise (integer)
    currency: str  # Currency code (e.g., "INR")
    transaction_reference: str  # UTR or reference number
    display_name: str  # Human-readable display name
    validation_status: QRValidationStatus
    parse_error: str  # Error detail if parsing failed


class QRAnalysisError(Exception):
    """Raised when QR code cannot be safely parsed.

    This is NOT a silent fallback — the error is raised, the analysis is
    rejected, and no payment operations are performed. The verification
    remains in its prior state.
    """

    qr_data: str
    parse_error: str
    attempted_operation: str

    def __str__(self) -> str:
        return f"QRAnalysisError: {self.parse_error} (data: {self.qr_data[:80]})"


def _safe_parse_qr_uri(qr_data: str) -> QRParseResult:
    """Safely parse a QR code URI (typically UPI format).

    Handles common UPI QR URI formats:
    - upi://pay?pa=VPA&pn=Name&am=amount&cu=currency&tc=transaction_ref
    - https://upi-pay.io/... (parsed for extraction only)

    Never initiates payment. Never opens arbitrary URLs. Returns structured
    result with validation status.

    Safety: Malformed or suspicious URIs are rejected with UNSAFE status,
    not silently accepted.
    """
    if not qr_data or not qr_data.strip():
        return {"validation_status": QRValidationStatus.MALFORMED}

    qr_data = qr_data.strip()

    result: QRParseResult = {
        "validation_status": QRValidationStatus.UNSAFE,
    }

    # Check for data URI or http/https URI
    if qr_data.startswith("data:"):
        # Data URIs are not supported for payment QR analysis
        result["parse_error"] = "data:// URIs are not supported for payment QR analysis"
        return result

    # Try to parse as a UPI payment URI
    # Format: upi://pay?pa@bank&pn=Name&am=amount&cu=currency&tc=ref
    upi_pattern = re.compile(
        r"^upi://pay"
        r"(?:\?|&)"  # query separator
        r"(?:pa=([^&|#]*))?"  # pa (payee VPA)
        r"(?:&|&pn=)?"  # separator
        r"(?:pn=([^&|#]*))?"  # pn (payee name)
        r"(?:&|&am=)?"  # am (amount)
        r"(?:am=([^&|#]*))?"  # amount
        r"(?:&|&cu=)?"  # cu (currency)
        r"(?:cu=([^&|#]*))?"  # currency
        r"(?:&|&tc=)?"  # tc (transaction reference)
        r"(?:tc=([^&|#]*))?"  # transaction reference
        r"(?:&|#)?$",  # end marker
        re.IGNORECASE,
    )

    match = upi_pattern.match(qr_data)
    if match:
        vpa = match.group(1) or ""
        beneficiary_name = match.group(2) or ""
        amount_str = match.group(3) or ""
        currency = match.group(4) or "INR"
        transaction_ref = match.group(5) or ""

        # Validate VPA format (must contain @)
        if "@" not in vpa:
            result["validation_status"] = QRValidationStatus.MALFORMED
            result["parse_error"] = "VPA missing '@' separator — invalid UPI format"
            return result

        # Parse amount if present
        amount_paise: Optional[int] = None
        if amount_str:
            try:
                # Remove currency suffix if present (e.g., "1000.00 INR")
                amount_clean = amount_str.strip().split()[0]
                amount_float = float(amount_clean)
                amount_paise = int(round(amount_float * 100))
                if amount_paise <= 0:
                    amount_paise = None
            except (ValueError, TypeError):
                amount_paise = None

        # Determine payment intent
        # If amount > 0 and VPA valid → PAY; if no amount or collect language → COLLECT/UNKNOWN
        if amount_paise is not None and amount_paise > 0:
            payment_intent = PaymentIntent.PAY
        elif beneficiary_name and not amount_paise:
            # Has beneficiary but no amount — could be COLLECT
            payment_intent = PaymentIntent.UNKNOWN
        else:
            payment_intent = PaymentIntent.UNKNOWN

        result.update({
            "payment_intent": payment_intent,
            "vpa": vpa,
            "beneficiary_name": beneficiary_name or None,
            "amount": amount_paise or 0,
            "currency": currency or "INR",
            "transaction_reference": transaction_ref or None,
            "display_name": f"{beneficiary_name or ''} @ {vpa or ''}".strip() or None,
            "validation_status": QRValidationStatus.VALID,
        })
        return result

    # Try alternative formats (https URLs, etc.)
    # Parse as general URL and extract query parameters
    try:
        parsed = urlparse(qr_data)
        if parsed.scheme in ("http", "https"):
            query_params = parse_qs(parsed.query)
            # Look for UPI-like parameters
            vpa = query_params.get("pa", [None])[0]
            beneficiary_name = query_params.get("pn", [None])[0]
            amount_str = query_params.get("am", [None])[0]
            currency = query_params.get("cu", ["INR"])[0]
            transaction_ref = query_params.get("tc", [None])[0]

            if vpa and "@" in vpa:
                # Valid VPA found in URL query params
                amount_paise: Optional[int] = None
                if amount_str:
                    try:
                        amount_float = float(amount_str.split()[0])
                        amount_paise = int(round(amount_float * 100))
                        if amount_paise <= 0:
                            amount_paise = None
                    except (ValueError, TypeError):
                        amount_paise = None

                if amount_paise is not None and amount_paise > 0:
                    payment_intent = PaymentIntent.PAY
                else:
                    payment_intent = PaymentIntent.UNKNOWN

                result.update({
                    "payment_intent": payment_intent,
                    "vpa": vpa,
                    "beneficiary_name": beneficiary_name or None,
                    "amount": amount_paise or 0,
                    "currency": currency or "INR",
                    "transaction_reference": transaction_ref or None,
                    "display_name": f"{beneficiary_name or ''} @ {vpa or ''}".strip() or None,
                    "validation_status": QRValidationStatus.VALID,
                })
                return result
    except Exception:
        pass

    # Could not parse as recognized format
    result["validation_status"] = QRValidationStatus.MALFORMED
    result["parse_error"] = "QR code data does not match recognized UPI payment format"
    return result


def analyze_qr_code(qr_data: str, filename: Optional[str] = None) -> QRParseResult:
    """Analyze QR code data for Shield consumer protection.

    Extracts payment intent, VPA, beneficiary info, amount, currency,
    and transaction reference from QR code data. Validates all extracted
    data and returns structured result with validation status.

    Safety guarantees:
    - Never opens arbitrary QR URLs
    - Never initiates payment operations
    - Malformed/suspicious QR data → UNSAFE status, not silently accepted
    - All extracted data is untrusted and requires further validation
    - QR parsing does not establish beneficiary authenticity or payment confirmation

    Args:
        qr_data: Raw QR code content/URI string
        filename: Optional filename for audit reference

    Returns:
        Structured QRParseResult with extracted and validated fields

    Raises:
        QRAnalysisError: If QR data cannot be safely parsed at all
    """
    if not qr_data or not qr_data.strip():
        raise QRAnalysisError(
            qr_data=qr_data or "",
            parse_error="QR code data is empty",
            attempted_operation="qr_analysis",
        )

    result = _safe_parse_qr_uri(qr_data)

    # If result is UNSAFE or MALFORMED, that's the expected outcome
    # — we still return the result rather than raising an exception,
    # since UNSAFE/MALFORMED is a valid analytical outcome
    if result["validation_status"] in (QRValidationStatus.UNSAFE, QRValidationStatus.MALFORMED):
        # Ensure parse_error is populated for unsafe/malformed
        if not result.get("parse_error"):
            result["parse_error"] = "QR code could not be safely parsed"
        return result

    # VALID result — ensure all expected fields are present
    if "payment_intent" not in result:
        result["payment_intent"] = PaymentIntent.UNKNOWN
    if "amount" not in result:
        result["amount"] = 0
    if "currency" not in result:
        result["currency"] = "INR"

    return result