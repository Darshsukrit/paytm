"""Sarvam AI TTS adapter implementation."""

from __future__ import annotations

import logging
from typing import Optional

import aiohttp

from rakshak_verify.infrastructure.adapters.tts.tts_adapter_protocol import (
    TTSAdapterProtocol,
    TTSConfigurationError,
    TTSError,
    TTSRequest,
    TTSResponse,
    TTSUnavailableError,
)
from rakshak_verify.infrastructure.config.settings import Settings

logger = logging.getLogger(__name__)


class SarvamTTSAdapter(TTSAdapterProtocol):
    """Sarvam AI Text-to-Speech adapter.

    Uses Sarvam AI's TTS API to synthesize speech from text.
    """

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.sarvam.ai",
        tts_endpoint: str = "/text-to-speech",
        default_model: str = "bulbul:v1",
        default_language: str = "hi-IN",
        default_speaker: str = "meera",
        timeout_seconds: float = 30.0,
    ) -> None:
        """Initialize the Sarvam TTS adapter.

        Args:
            api_key: Sarvam API key for authentication.
            base_url: Base URL for Sarvam API.
            tts_endpoint: TTS endpoint path.
            default_model: Default TTS model to use.
            default_language: Default language code.
            default_speaker: Default speaker voice.
            timeout_seconds: Request timeout in seconds.
        """
        if not api_key:
            raise TTSConfigurationError("Sarvam API key is required")

        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._tts_endpoint = tts_endpoint
        self._default_model = default_model
        self._default_language = default_language
        self._default_speaker = default_speaker
        self._timeout = aiohttp.ClientTimeout(total=timeout_seconds)
        self._session: Optional[aiohttp.ClientSession] = None

    @classmethod
    def from_settings(cls, settings: Settings) -> "SarvamTTSAdapter":
        """Create adapter from application settings.

        Args:
            settings: Application settings.

        Returns:
            Configured SarvamTTSAdapter instance.

        Raises:
            TTSConfigurationError: If required settings are missing.
        """
        if not settings.sarvam_api_key:
            raise TTSConfigurationError(
                "Sarvam API key not configured. Set SARVAM_API_KEY environment variable."
            )

        return cls(
            api_key=settings.sarvam_api_key,
            base_url=settings.sarvam_base_url,
            tts_endpoint=settings.sarvam_tts_endpoint,
            default_model=settings.sarvam_tts_model,
            default_language=settings.sarvam_tts_language,
            default_speaker=settings.sarvam_tts_speaker,
        )

    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create aiohttp session."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self._timeout)
        return self._session

    async def close(self) -> None:
        """Close the HTTP session."""
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None

    def is_configured(self) -> bool:
        """Check if the adapter is configured."""
        return bool(self._api_key)

    async def health_check(self) -> bool:
        """Check if the Sarvam API is reachable."""
        try:
            session = await self._get_session()
            async with session.get(
                f"{self._base_url}/health",
                headers={"Authorization": f"Bearer {self._api_key}"},
            ) as response:
                return response.status == 200
        except Exception as e:
            logger.warning("Sarvam health check failed: %s", e)
            return False

    async def synthesize(self, request: TTSRequest) -> TTSResponse:
        """Synthesize speech from text using Sarvam AI.

        Args:
            request: TTS request with text and optional parameters.

        Returns:
            TTSResponse with audio data.

        Raises:
            TTSUnavailableError: If the service is unavailable.
            TTSError: If synthesis fails.
        """
        if not self._api_key:
            raise TTSConfigurationError("Sarvam API key not configured")

        session = await self._get_session()

        # Use request parameters or defaults
        model = request.model or self._default_model
        language = request.language or self._default_language
        speaker = request.speaker or self._default_speaker

        payload = {
            "text": request.text,
            "model": model,
            "language": language,
            "speaker": speaker,
        }

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        url = f"{self._base_url}{self._tts_endpoint}"

        try:
            logger.debug(
                "Sending TTS request to Sarvam: model=%s, language=%s, speaker=%s",
                model,
                language,
                speaker,
            )

            async with session.post(url, json=payload, headers=headers) as response:
                if response.status == 401:
                    raise TTSConfigurationError("Invalid Sarvam API key")
                elif response.status == 429:
                    raise TTSUnavailableError("Sarvam API rate limit exceeded")
                elif response.status >= 500:
                    raise TTSUnavailableError(f"Sarvam API error: {response.status}")
                elif response.status != 200:
                    error_text = await response.text()
                    raise TTSError(f"Sarvam API error {response.status}: {error_text}")

                audio_data = await response.read()

                if not audio_data:
                    raise TTSError("Empty audio response from Sarvam API")

                content_type = response.headers.get("Content-Type", "audio/wav")

                logger.debug("TTS synthesis successful: %d bytes", len(audio_data))
                return TTSResponse(audio_data=audio_data, content_type=content_type)

        except aiohttp.ClientError as e:
            logger.error("Sarvam TTS request failed: %s", e)
            raise TTSUnavailableError(f"Failed to connect to Sarvam API: {e}") from e
        except TTSConfigurationError:
            raise
        except TTSUnavailableError:
            raise
        except TTSError:
            raise
        except Exception as e:
            logger.error("Unexpected error in Sarvam TTS: %s", e)
            raise TTSError(f"Unexpected TTS error: {e}") from e


class MockTTSAdapter(TTSAdapterProtocol):
    """Mock TTS adapter for testing and development.

    Returns silent audio data without calling external services.
    """

    def __init__(self, default_duration: float = 1.0) -> None:
        """Initialize mock adapter.

        Args:
            default_duration: Default duration of generated audio in seconds.
        """
        self._default_duration = default_duration

    def is_configured(self) -> bool:
        """Mock adapter is always configured."""
        return True

    async def health_check(self) -> bool:
        """Mock health check always passes."""
        return True

    async def synthesize(self, request: TTSRequest) -> TTSResponse:
        """Generate mock audio data (silent WAV)."""
        # Generate a minimal valid WAV file (44 bytes header + 1 second of silence at 8kHz mono)
        # This is a proper WAV header for 1 second of 8-bit mono silence at 8kHz
        sample_rate = 8000
        duration_samples = int(self._default_duration * sample_rate)

        # WAV header (44 bytes)
        import struct

        wav_header = struct.pack(
            "<4sI4s4sIHHIIHH4sI",
            b"RIFF",  # ChunkID
            36 + duration_samples,  # ChunkSize
            b"WAVE",  # Format
            b"fmt ",  # Subchunk1ID
            16,  # Subchunk1Size (PCM)
            1,  # AudioFormat (PCM)
            1,  # NumChannels (mono)
            sample_rate,  # SampleRate
            sample_rate,  # ByteRate (SampleRate * NumChannels * BitsPerSample/8)
            1,  # BlockAlign (NumChannels * BitsPerSample/8)
            8,  # BitsPerSample
            b"data",  # Subchunk2ID
            duration_samples,  # Subchunk2Size
        )

        # Silent audio data
        audio_data = wav_header + b"\x00" * duration_samples

        return TTSResponse(
            audio_data=audio_data,
            content_type="audio/wav",
            duration_seconds=self._default_duration,
        )
