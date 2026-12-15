"""Official signed Paytm contract and financial failure regression tests."""

import json
from dataclasses import replace

import httpx
import paytmchecksum
import pytest

from rakshak_verify.domain.exceptions import (
    ChecksumValidationError,
    ProviderResponseError,
    ProviderUnavailableError,
)
from rakshak_verify.domain.services.paytm_adapter_protocol import PaytmOrderStatusRequest
from rakshak_verify.infrastructure.adapters.paytm.paytm_adapter import PaytmAdapter

KEY = "1234567890123456"
BODY = {
    "resultInfo": {"resultStatus": "TXN_SUCCESS", "resultCode": "01"},
    "orderId": "order_1",
    "mid": "mid_1",
    "txnAmount": "10.00",
    "txnId": "txn_1",
}
REQUEST = PaytmOrderStatusRequest("order_1", 1000, "tenant_1")


def envelope(body, signed=True):
    raw = json.dumps(body, indent=2)
    signature = paytmchecksum.generateSignature(raw, KEY) if signed else "invalid"
    return '{"head":' + json.dumps({"signature": signature}) + ',"body":' + raw + "}"


async def adapter_for(response=None, error=None):
    adapter = PaytmAdapter("mid_1", KEY, tenant_id="tenant_1")
    await adapter._client.aclose()

    def handle(request):
        payload = json.loads(request.content)
        assert request.url.path == "/v3/order/status"
        assert payload["body"] == {"mid": "mid_1", "orderId": "order_1"}
        assert paytmchecksum.verifySignature(
            json.dumps(payload["body"], separators=(",", ":")), KEY, payload["head"]["signature"]
        )
        if error:
            raise error
        return response or httpx.Response(200, text=envelope(BODY))

    adapter._client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    return adapter


@pytest.mark.asyncio
async def test_actual_provider_amount_and_signature():
    body = {**BODY, "txnAmount": "9.99"}
    adapter = await adapter_for(httpx.Response(200, text=envelope(body)))
    try:
        result = await adapter.query_order_status(REQUEST)
        assert result.amount_paise == 999
        assert result.state.value == "MISMATCH"
        assert result.error_code == "AMOUNT_MISMATCH"
        assert "signature" not in result.raw_request
    finally:
        await adapter.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize("amount", [None, "NaN", "1.005", 10.00, True, "-1.00"])
async def test_missing_or_invalid_provider_amount_never_verifies(amount):
    adapter = await adapter_for(httpx.Response(200, text=envelope({**BODY, "txnAmount": amount})))
    try:
        with pytest.raises(ProviderResponseError):
            await adapter.query_order_status(REQUEST)
    finally:
        await adapter.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize("field,value", [("mid", "foreign_mid"), ("orderId", "foreign_order")])
async def test_provider_scope_mismatch(field, value):
    adapter = await adapter_for(httpx.Response(200, text=envelope({**BODY, field: value})))
    try:
        assert (await adapter.query_order_status(REQUEST)).state.value == "MISMATCH"
    finally:
        await adapter.aclose()


@pytest.mark.asyncio
async def test_invalid_signature_rejected():
    adapter = await adapter_for(httpx.Response(200, text=envelope(BODY, signed=False)))
    try:
        with pytest.raises(ChecksumValidationError):
            await adapter.query_order_status(REQUEST)
    finally:
        await adapter.aclose()


@pytest.mark.asyncio
async def test_timeout_and_http_error_are_unavailable():
    for response, error in [(httpx.Response(503), None), (None, httpx.ReadTimeout("secret"))]:
        adapter = await adapter_for(response, error)
        try:
            with pytest.raises(ProviderUnavailableError) as exc:
                await adapter.query_order_status(REQUEST)
            assert "secret" not in str(exc.value)
        finally:
            await adapter.aclose()


@pytest.mark.asyncio
async def test_credentials_cannot_be_used_for_another_tenant():
    adapter = await adapter_for()
    try:
        with pytest.raises(ProviderUnavailableError):
            await adapter.query_order_status(replace(REQUEST, merchant_id="foreign"))
    finally:
        await adapter.aclose()
