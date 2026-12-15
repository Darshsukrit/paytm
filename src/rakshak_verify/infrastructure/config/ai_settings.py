"""Server-side AI extraction configuration — Gemini credentials and limits.

All configuration is read from environment variables on the server.
Never expose GEMINI_API_KEY to frontend code, logs, or API responses.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

from dotenv import dotenv_values


@dataclass(frozen=True, slots=True)
class AISettings:
    """Server-side configuration for the Gemini AI extraction provider."""

    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-2.5-flash"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_timeout_seconds: float = 15.0
    gemini_max_retries: int = 2
    min_image_width: int = 100
    min_image_height: int = 100

    def __repr__(self) -> str:
        masked = "***REDACTED***" if self.gemini_api_key else "None"
        return (
            f"AISettings(gemini_api_key={masked}, gemini_model={self.gemini_model!r}, "
            f"gemini_timeout_seconds={self.gemini_timeout_seconds}, "
            f"gemini_max_retries={self.gemini_max_retries})"
        )

    @property
    def is_configured(self) -> bool:
        """Return True only when a non-empty server-side Gemini API key is set."""
        return bool(self.gemini_api_key and self.gemini_api_key.strip())

    def require_configured(self) -> str:
        """Return the API key or raise ValueError if unconfigured."""
        if not self.is_configured or self.gemini_api_key is None:
            raise ValueError("GEMINI_API_KEY is not configured on the server")
        return self.gemini_api_key.strip()

    @classmethod
    def from_environ(cls) -> "AISettings":
        """Load AI settings from environment variables with strict bounds."""
        environment = {
            key: value
            for key, value in {**dotenv_values(".env"), **os.environ}.items()
            if value is not None
        }
        raw_timeout = float(environment.get("GEMINI_TIMEOUT_SECONDS", "15.0"))
        if raw_timeout <= 0 or raw_timeout > 60:
            raise ValueError("GEMINI_TIMEOUT_SECONDS must be between 0 and 60")

        raw_retries = int(environment.get("GEMINI_MAX_RETRIES", "2"))
        if raw_retries < 0 or raw_retries > 3:
            raise ValueError("GEMINI_MAX_RETRIES must be between 0 and 3")

        min_w = int(environment.get("AI_MIN_IMAGE_WIDTH", "100"))
        min_h = int(environment.get("AI_MIN_IMAGE_HEIGHT", "100"))
        if min_w <= 0 or min_h <= 0:
            raise ValueError("AI_MIN_IMAGE_WIDTH and AI_MIN_IMAGE_HEIGHT must be positive")

        api_key = environment.get("GEMINI_API_KEY")
        if api_key is not None and api_key.strip() == "":
            api_key = None

        return cls(
            gemini_api_key=api_key,
            gemini_model=environment.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
            or "gemini-2.5-flash",
            gemini_base_url=environment.get(
                "GEMINI_BASE_URL",
                "https://generativelanguage.googleapis.com/v1beta",
            ).rstrip("/"),
            gemini_timeout_seconds=raw_timeout,
            gemini_max_retries=raw_retries,
            min_image_width=min_w,
            min_image_height=min_h,
        )
