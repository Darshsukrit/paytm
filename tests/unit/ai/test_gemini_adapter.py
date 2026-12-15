"""Unit tests for GeminiAdapter using httpx.MockTransport (no live network calls)."""

from __future__ import annotations

import json
import logging
import httpx
import pytest

from rakshak_verify.domain.services.ai_provider_protocol import (
    AIAuthError,
    AIConfigurationError,
    AIEmptyResponseError,
    AIRateLimitError,
    AITimeoutError,
    AIUnavailableError,
)
from rakshak_verify.infrastructure.config.ai_settings import AISettings
from rakshak_verify.modules.ai_gateway.gemini_adapter import GeminiAdapter


def _settings(api_key: str | None = "secret-gemini-key-12345", retries: int = 1) -> AISettings:
    return AISettings(
        gemini_api_key=api_key,
        gemini_model="gemini-2.5-flash",
        gemini_timeout_seconds=5.0,
        gemini_max_retries=retries,
    )


class TestGeminiAdapter:
    @pytest.mark.asyncio
    async def test_successful_extraction_sends_key_in_header_not_url(self) -> None:
        captured_urls: list[str] = []
        captured_headers: list[dict[str, str]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured_urls.append(str(request.url))
            captured_headers.append(dict(request.headers))
            return httpx.Response(
                200,
                json={
                    "modelVersion": "gemini-2.5-flash-001",
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {
                                                "utr_reference": "UTR123456789",
                                                "amount_in_paise": 50000,
                                                "is_unreadable": False,
                                            }
                                        )
                                    }
                                ]
                            }
                        }
                    ],
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            adapter = GeminiAdapter(_settings(), client=client)
            raw = await adapter.extract_raw(b"fakeimg", "image/png", "corr-1")

        assert "secret-gemini-key-12345" not in captured_urls[0]
        assert captured_headers[0]["x-goog-api-key"] == "secret-gemini-key-12345"
        assert raw.model_version == "gemini-2.5-flash-001"
        assert "UTR123456789" in raw.raw_text

    @pytest.mark.asyncio
    async def test_missing_api_key_raises_configuration_error(self) -> None:
        adapter = GeminiAdapter(_settings(api_key=None))
        with pytest.raises(AIConfigurationError):
            await adapter.extract_raw(b"img", "image/png", "corr-2")

    @pytest.mark.asyncio
    async def test_empty_response_raises_empty_error(self) -> None:
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"candidates": []})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            adapter = GeminiAdapter(_settings(), client=client)
            with pytest.raises(AIEmptyResponseError):
                await adapter.extract_raw(b"img", "image/png", "corr-3")

    @pytest.mark.asyncio
    async def test_http_401_does_not_retry_and_raises_auth_error(self) -> None:
        calls = 0

        def handler(_request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(401, json={"error": {"message": "API key invalid"}})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            adapter = GeminiAdapter(_settings(retries=2), client=client)
            with pytest.raises(AIAuthError):
                await adapter.extract_raw(b"img", "image/png", "corr-4")
        assert calls == 1

    @pytest.mark.asyncio
    async def test_http_429_retries_bounded_and_raises_rate_limit(self) -> None:
        calls = 0

        def handler(_request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(429, json={"error": {"message": "Quota exceeded"}})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            adapter = GeminiAdapter(_settings(retries=1), client=client)
            with pytest.raises(AIRateLimitError):
                await adapter.extract_raw(b"img", "image/png", "corr-5")
        assert calls == 2

    @pytest.mark.asyncio
    async def test_http_503_retries_and_raises_unavailable(self) -> None:
        calls = 0

        def handler(_request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(503, text="Upstream down")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            adapter = GeminiAdapter(_settings(retries=1), client=client)
            with pytest.raises(AIUnavailableError):
                await adapter.extract_raw(b"img", "image/png", "corr-6")
        assert calls == 2

    @pytest.mark.asyncio
    async def test_timeout_raises_timeout_error(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("Timed out", request=request)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            adapter = GeminiAdapter(_settings(retries=0), client=client)
            with pytest.raises(AITimeoutError):
                await adapter.extract_raw(b"img", "image/png", "corr-7")

    @pytest.mark.asyncio
    async def test_network_error_redacts_api_key_in_exception_and_logs(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        secret = "super-secret-gemini-key"

        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError(f"Failed connecting with key={secret}", request=request)

        with caplog.at_level(logging.WARNING):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                adapter = GeminiAdapter(_settings(api_key=secret, retries=0), client=client)
                with pytest.raises(AIUnavailableError) as exc_info:
                    await adapter.extract_raw(b"img", "image/png", "corr-8")

        assert secret not in str(exc_info.value)
        assert secret not in caplog.text
        assert secret not in repr(_settings(api_key=secret))
