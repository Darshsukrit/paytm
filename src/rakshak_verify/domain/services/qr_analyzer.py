"""Parse submitted payment QR text without fetching URLs or initiating payments."""

import re
from decimal import Decimal
from enum import Enum
from typing import TypedDict
from urllib.parse import parse_qsl, urlsplit


class PaymentIntent(str, Enum):
    PAY = "PAY"
    COLLECT = "COLLECT"
    UNKNOWN = "UNKNOWN"


class QRValidationStatus(str, Enum):
    VALID = "valid"
    MALFORMED = "malformed"
    UNSUPPORTED = "unsupported"
    UNSAFE = "unsafe"


class QRParseResult(TypedDict, total=False):
    payment_intent: PaymentIntent
    vpa: str
    beneficiary_name: str
    amount: int | None
    currency: str
    transaction_reference: str
    display_name: str
    validation_status: QRValidationStatus
    parse_error: str


class QRAnalysisError(ValueError):
    pass


def analyze_qr_code(qr_data: str, filename: str | None = None) -> QRParseResult:
    if not qr_data or not qr_data.strip():
        return {
            "validation_status": QRValidationStatus.MALFORMED,
            "parse_error": "QR text is empty",
        }
    try:
        uri = urlsplit(qr_data.strip())
        if uri.scheme.lower() != "upi" or uri.netloc.lower() != "pay":
            return {
                "validation_status": QRValidationStatus.UNSAFE,
                "parse_error": "Expected a UPI payment URI",
            }
        if uri.path not in {"", "/"} or uri.fragment:
            raise ValueError("Unexpected URI path or fragment")
        pairs = parse_qsl(uri.query, keep_blank_values=True, strict_parsing=True, max_num_fields=40)
        values = dict(pairs)
        if len(values) != len(pairs):
            raise ValueError("Duplicate QR parameters")
        vpa = values.get("pa", "")
        if not re.fullmatch(r"[A-Za-z0-9._-]{2,128}@[A-Za-z0-9.-]{2,64}", vpa):
            raise ValueError("Invalid payee address")
        if values.get("cu", "INR") != "INR":
            raise ValueError("Only INR amounts are supported")
        amount: int | None = None
        if "am" in values:
            raw = values["am"]
            if not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,2})?", raw):
                raise ValueError("Invalid QR amount")
            amount = int(Decimal(raw) * 100)
            if not 0 < amount <= 2_147_483_647:
                raise ValueError("QR amount is outside the supported range")
        return {
            "validation_status": QRValidationStatus.VALID,
            "payment_intent": PaymentIntent.PAY,
            "vpa": vpa,
            "beneficiary_name": values.get("pn", ""),
            "amount": amount,
            "currency": "INR",
            "transaction_reference": values.get("tr", values.get("tc", "")),
            "display_name": values.get("pn", vpa),
        }
    except ValueError:
        return {
            "validation_status": QRValidationStatus.MALFORMED,
            "parse_error": "Invalid or ambiguous payment QR parameters",
        }
