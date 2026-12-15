"""Paytm's official checksum library and exact JSON body extraction."""

import json
from typing import Any

import paytmchecksum as PaytmChecksum

from rakshak_verify.domain.exceptions import ChecksumValidationError, ProviderResponseError


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def signed_body(raw: str, merchant_key: str) -> dict[str, Any]:
    """Verify the exact body substring, rejecting duplicate or ambiguous keys."""
    try:
        envelope = json.loads(raw, object_pairs_hook=_unique_object)
        if not isinstance(envelope, dict) or not isinstance(envelope.get("body"), dict):
            raise ValueError("Missing body")
        signature = envelope["head"]["signature"]
        if not isinstance(signature, str) or len(signature) > 512:
            raise ValueError("Invalid signature")
        decoder = json.JSONDecoder()
        index = raw.index("{") + 1
        body_text = ""
        while True:
            while raw[index].isspace():
                index += 1
            if raw[index] == "}":
                break
            key, index = decoder.raw_decode(raw, index)
            while raw[index].isspace():
                index += 1
            if raw[index] != ":":
                raise ValueError("Invalid envelope")
            index += 1
            while raw[index].isspace():
                index += 1
            start = index
            _, index = decoder.raw_decode(raw, index)
            if key == "body":
                body_text = raw[start:index]
            while raw[index].isspace():
                index += 1
            if raw[index] == ",":
                index += 1
            elif raw[index] == "}":
                break
        valid = PaytmChecksum.verifySignature(body_text, merchant_key, signature)
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        raise ChecksumValidationError("Invalid Paytm signature or envelope") from exc
    if not valid:
        raise ChecksumValidationError("Invalid Paytm signature")
    return envelope["body"]


def amount_to_paise(value: object) -> int:
    """Parse the provider's decimal INR string without float rounding."""
    import re
    from decimal import Decimal

    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", value):
        raise ProviderResponseError("Invalid provider amount")
    return int(Decimal(value) * 100)
