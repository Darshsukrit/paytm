"""Complaint Classifier — Resolve grievance intelligence.

Classifies complaints into 8 categories as specified in Phase 2 instructions.
All classifications are deterministic and based on extracted transaction
information — the AI classification layer may propose categories but must
validate all extracted fields.

Do not invent missing transaction identifiers. Do not claim that a transaction
was located merely because an AI model extracted a plausible reference number.
Handle missing, ambiguous and conflicting transaction references safely.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional


class ComplaintCategory(str, Enum):
    """8 complaint categories as specified in Phase 2 instructions."""

    # Amount debited but beneficiary not credited
    AMOUNT_NOT_CREDITED = "amount_not_credited"

    # Amount debited but merchant not credited
    AMOUNT_NOT_MERCHANT_CREDITED = "amount_not_merchant_credited"

    # Pending transaction — money debited but status unknown
    PENDING_TRANSACTION = "pending_transaction"

    # Duplicate transaction — same UTR/trx ID seen multiple times
    DUPLICATE_TRANSACTION = "duplicate_transaction"

    # Wrong transaction reference — UTR or reference doesn't match
    WRONG_TRANSACTION_REFERENCE = "wrong_transaction_reference"

    # Refund not received — refund expected but not processed
    REFUND_NOT_RECEIVED = "refund_not_received"

    # Suspected unauthorized transaction — customer did not authorize
    SUSPECTED_UNAUTHORIZED = "suspected_unauthorized"

    # Other / unclear — cannot be classified into any specific category
    OTHER_UNCLEAR = "other_unclear"


# Classification rules (deterministic, not AI-dependent)
# These rules are based on extracted fields from the complaint and associated transaction

_COMPLAINT_KEYWORDS: dict[ComplaintCategory, list[str]] = {
    ComplaintCategory.AMOUNT_NOT_CREDITED: [
        "not credited", "not received", "beneficiary not credited",
        "receiver did not get", "payee did not receive",
    ],
    ComplaintCategory.AMOUNT_NOT_MERCHANT_CREDITED: [
        "merchant not credited", "merchant did not receive",
        "shop did not receive", "vendor not paid",
    ],
    ComplaintCategory.PENDING_TRANSACTION: [
        "pending", "processing", "under review", "awaiting confirmation",
        "status unknown", "pending settlement",
    ],
    ComplaintCategory.DUPLICATE_TRANSACTION: [
        "duplicate", "same UTR", "same transaction", "repeated",
        "double debited", "twice debited",
    ],
    ComplaintCategory.WRONG_TRANSACTION_REFERENCE: [
        "wrong reference", "incorrect UTR", "wrong transaction",
        "UTR does not match", "reference number incorrect",
    ],
    ComplaintCategory.REFUND_NOT_RECEIVED: [
        "refund not received", "refund pending", "refund delayed",
        "refund processed but not received", "money back not received",
    ],
    ComplaintCategory.SUSPECTED_UNAUTHORIZED: [
        "unauthorized", "without permission", "not by me",
        "fraud", "scam", "without my consent",
    ],
    ComplaintCategory.OTHER_UNCLEAR: [
        "other", "unclear", "something else", "different issue",
        "not listed above",
    ],
}


def classify_complaint(
    extracted_text: str,
    associated_transaction_id: Optional[str] = None,
    amount_paise: Optional[int] = None,
    timestamp: Optional[str] = None,
    payment_channel: Optional[str] = None,
) -> ComplaintCategory:
    """Classify a complaint into one of 8 categories based on deterministic rules.

    The AI classification layer may propose a category, but all extracted fields
    must be validated before classification. Missing or ambiguous references
    should be handled safely — do not invent transaction identifiers.

    Classification priority (first matching category wins):
    1. SUSPECTED_UNAUTHORIZED — explicit unauthorized/fraud claims
    2. AMOUNT_NOT_CREDITED — beneficiary not credited
    3. AMOUNT_NOT_MERCHANT_CREDITED — merchant not credited
    4. PENDING_TRANSACTION — status unknown, pending
    5. DUPLICATE_TRANSACTION — same UTR/trx ID seen multiple times
    6. WRONG_TRANSACTION_REFERENCE — reference doesn't match
    7. REFUND_NOT_RECEIVED — refund not received
    8. OTHER_UNCLEAR — cannot be classified into any specific category

    Args:
        extracted_text: The complaint text to classify (treated as untrusted)
        associated_transaction_id: Optional UTR/trx ID from associated transaction
        amount_paise: Optional amount in paise from associated transaction
        timestamp: Optional timestamp of the transaction
        payment_channel: Optional payment channel (UPI, IMPS, NEFT, etc.)

    Returns:
        ComplaintCategory — one of the 8 defined categories
    """
    lower = extracted_text.lower() if extracted_text else ""

    # Check each category in priority order

    # 1. SUSPECTED_UNAUTHORIZED — explicit unauthorized/fraud claims
    unauthorized_keywords = [
        "unauthorized", "without permission", "not by me",
        "fraud", "scam", "without my consent",
    ]
    if any(kw in lower for kw in unauthorized_keywords):
        return ComplaintCategory.SUSPECTED_UNAUTHORIZED

    # 2. AMOUNT_NOT_CREDITED — beneficiary not credited
    amount_not_credited_keywords = [
        "not credited", "not received", "beneficiary not credited",
        "receiver did not get", "payee did not receive",
    ]
    if any(kw in lower for kw in amount_not_credited_keywords):
        return ComplaintCategory.AMOUNT_NOT_CREDITED

    # 3. AMOUNT_NOT_MERCHANT_CREDITED — merchant not credited
    amount_not_merchant_keywords = [
        "merchant not credited", "merchant did not receive",
        "shop did not receive", "vendor not paid",
    ]
    if any(kw in lower for kw in amount_not_merchant_keywords):
        return ComplaintCategory.AMOUNT_NOT_MERCHANT_CREDITED

    # 4. PENDING_TRANSACTION — status unknown, pending
    pending_keywords = [
        "pending", "processing", "under review", "awaiting confirmation",
        "status unknown", "pending settlement",
    ]
    if any(kw in lower for kw in pending_keywords):
        return ComplaintCategory.PENDING_TRANSACTION

    # 5. DUPLICATE_TRANSACTION — same UTR/trx ID seen multiple times
    duplicate_keywords = [
        "duplicate", "same UTR", "same transaction", "repeated",
        "double debited", "twice debited",
    ]
    if any(kw in lower for kw in duplicate_keywords):
        return ComplaintCategory.DUPLICATE_TRANSACTION

    # 6. WRONG_TRANSACTION_REFERENCE — reference doesn't match
    wrong_ref_keywords = [
        "wrong reference", "incorrect UTR", "wrong transaction",
        "UTR does not match", "reference number incorrect",
    ]
    if any(kw in lower for kw in wrong_ref_keywords):
        return ComplaintCategory.WRONG_TRANSACTION_REFERENCE

    # 7. REFUND_NOT_RECEIVED — refund not received
    refund_keywords = [
        "refund not received", "refund pending", "refund delayed",
        "refund processed but not received", "money back not received",
    ]
    if any(kw in lower for kw in refund_keywords):
        return ComplaintCategory.REFUND_NOT_RECEIVED

    # 8. OTHER_UNCLEAR — cannot be classified into any specific category
    # This is the fallback — always matches if nothing else matched
    return ComplaintCategory.OTHER_UNCLEAR