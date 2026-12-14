"""TTS (Text-to-Speech) adapter protocol — defines the interface for TTS providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True, slots=True)
class TTSRequest:
    """Request for text-to-speech synthesis."""

    text: str
    language: str = "hi-IN"
    speaker: str = "meera"
    model: str = "bulbul:v1"


@dataclass(frozen=True, slots=True)
class TTSResponse:
    """Response from text-to-speech synthesis."""

    audio_data: bytes
    content_type: str = "audio/wav"
    duration_seconds: Optional[float] = None


class TTSAdapterProtocol(ABC):
    """Abstract protocol for TTS adapters.

    Implementations must provide text-to-speech synthesis.
    """

    @abstractmethod
    async def synthesize(self, request: TTSRequest) -> TTSResponse:
        """Synthesize speech from text.

        Args:
            request: TTS request with text and optional parameters.

        Returns:
            TTSResponse containing audio data and metadata.

        Raises:
            TTSError: If synthesis fails.
            TTSUnavailableError: If the TTS service is unavailable.
        """
        ...

    @abstractmethod
    def is_configured(self) -> bool:
        """Check if the TTS adapter is configured with valid credentials.

        Returns:
            True if configured, False otherwise.
        """
        ...

    @abstractmethod
    async def health_check(self) -> bool:
        """Check if the TTS service is healthy.

        Returns:
            True if healthy, False otherwise.
        """
        ...


class TTSError(Exception):
    """Base exception for TTS errors."""

    pass


class TTSUnavailableError(TTSError):
    """Raised when TTS service is unavailable."""

    pass


class TTSConfigurationError(TTSError):
    """Raised when TTS adapter is not properly configured."""

    pass
