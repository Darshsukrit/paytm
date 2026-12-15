"""AI extraction provider protocol and typed failure hierarchy."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


class AIProviderError(Exception):
    """Base exception for AI extraction provider failures."""


class AIConfigurationError(AIProviderError):
    """Raised when server-side AI credentials or config are missing/invalid."""


class AIAuthError(AIProviderError):
    """Raised on HTTP 401/403 from the AI provider."""


class AIRateLimitError(AIProviderError):
    """Raised on HTTP 429 after bounded retries are exhausted."""


class AITimeoutError(AIProviderError):
    """Raised when the AI provider request times out."""


class AIUnavailableError(AIProviderError):
    """Raised on HTTP 5xx or network transport failures."""


class AIEmptyResponseError(AIProviderError):
    """Raised when the AI provider returns an empty or textless response."""


@dataclass(frozen=True, slots=True)
class RawProviderExtraction:
    """Raw text response and provider provenance returned by an AI adapter."""

    raw_text: str
    provider: str
    model_version: str


@runtime_checkable
class AIExtractionProviderProtocol(Protocol):
    """Port for server-side document/image field extraction providers."""

    @property
    def provider_name(self) -> str: ...

    @property
    def model_version(self) -> str: ...

    def is_configured(self) -> bool: ...

    async def extract_raw(
        self,
        content: bytes,
        mime_type: str,
        correlation_id: str,
    ) -> RawProviderExtraction: ...
