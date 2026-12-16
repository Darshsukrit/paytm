"""Regressions for the domain engines used by the Shield and Resolve endpoints."""

import pytest

from rakshak_verify.domain.services.complaint_classifier import classify_complaint
from rakshak_verify.domain.services.qr_analyzer import analyze_qr_code
from rakshak_verify.domain.services.risk_evaluator import RiskEvaluator
from rakshak_verify.domain.services.suspicious_message_analyzer import analyze_suspicious_message


@pytest.mark.parametrize(
    "text,category",
    [
        ("refund not received", "refund_not_received"),
        ("merchant not credited", "amount_not_merchant_credited"),
        ("duplicate payment pending", "duplicate_transaction"),
        ("wrong UTR does not match", "wrong_transaction_reference"),
        ("unauthorized payment", "suspected_unauthorized"),
    ],
)
def test_specific_complaint_categories(text, category):
    assert classify_complaint(text).value == category


def test_message_signals_are_evaluated():
    signals = analyze_suspicious_message(
        "Urgent! Share your OTP now or face legal action.", consent_present=True
    )
    risk, _, _ = RiskEvaluator().evaluate(signals)
    assert risk.value == "HIGH"
    assert signals.get_valid()


@pytest.mark.parametrize("amount", ["NaN", "Infinity", "-1", "0", "1.001", "1e3"])
def test_qr_rejects_invalid_amounts(amount):
    assert (
        analyze_qr_code(f"upi://pay?pa=shop@bank&am={amount}")["validation_status"] == "malformed"
    )


def test_qr_parameter_order_and_exact_amount():
    result = analyze_qr_code("upi://pay?am=10.01&pn=My%20Shop&pa=shop%40bank&cu=INR")
    assert result["validation_status"] == "valid"
    assert result["amount"] == 1001
    assert result["beneficiary_name"] == "My Shop"


def test_qr_ambiguous_and_external_urls():
    assert analyze_qr_code("upi://pay?pa=one@bank&pa=two@bank")["validation_status"] == "malformed"
    assert analyze_qr_code("https://example.com?pa=shop@bank")["validation_status"] == "unsafe"
