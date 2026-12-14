"""TTS (Text-to-Speech) adapters package."""

from rakshak_verify.infrastructure.adapters.tts.sarvam_adapter import (
    MockTTSAdapter,
    SarvamTTSAdapter,
)
from rakshak_verify.infrastructure.adapters.tts.tts_adapter_protocol import (
    TTSAdapterProtocol,
    TTSConfigurationError,
    TTSError,
    TTSRequest,
    TTSResponse,
    TTSUnavailableError,
)

__all__ = [
    "TTSAdapterProtocol",
    "TTSRequest",
    "TTSResponse",
    "TTSError",
    "TTSUnavailableError",
    "TTSConfigurationError",
    "SarvamTTSAdapter",
    "MockTTSAdapter",
]
