"""Application settings — Pydantic Settings with environment variable binding.

All configuration comes from environment variables. No hardcoded secrets.
Paytm credentials are optional — when absent, live integration reports
"not configured" rather than falling back to mock data in production.
"""

from __future__ import annotations

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Application
    app_name: str = "rakshak-verify"
    app_version: str = "0.1.0"
    debug: bool = False
    environment: str = Field(default="development", pattern="^(development|staging|production)$")

    # Server
    host: str = "0.0.0.0"  # nosec B104 - intentional for container deployments
    port: int = 8000
    workers: int = 1

    # Database
    database_url: str = Field(default="", description="PostgreSQL connection URL")

    # Security
    api_key_header_name: str = "X-API-Key"
    argon2_time_cost: int = 3
    argon2_memory_cost: int = 65536
    argon2_parallelism: int = 4

    # Paytm integration
    paytm_merchant_id: str | None = None
    paytm_merchant_key: str | None = None
    paytm_base_url: str = "https://securegw.paytm.in"
    paytm_order_status_path: str = "/theia/api/v3/order/status"
    paytm_adapter_mode: str = Field(
        default="mock",
        pattern="^(mock|live)$",
        description="mock for CI/tests, live for production with real credentials",
    )

    # Circuit breaker
    circuit_breaker_failure_threshold: int = 5
    circuit_breaker_recovery_timeout: int = 60  # seconds

    # API key cache (argon2id CPU bottleneck mitigation — P1 finding)
    api_key_cache_ttl_seconds: int = 300

    # JWT authentication
    jwt_secret_key: str = Field(default="", description="Secret key for signing JWT access tokens")
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30

    # Evidence
    evidence_chain_genesis_hash: str = "genesis"

    # Sarvam TTS (Speech/Voice Integration)
    sarvam_api_key: str | None = None
    sarvam_base_url: str = "https://api.sarvam.ai"
    sarvam_tts_endpoint: str = "/text-to-speech"
    sarvam_tts_model: str = "bulbul:v1"
    sarvam_tts_language: str = "hi-IN"  # Hindi (India) default
    sarvam_tts_speaker: str = "meera"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False

    @field_validator("paytm_adapter_mode")
    @classmethod
    def _validate_adapter_mode(cls, v: str) -> str:
        if v == "live" and not (cls.paytm_merchant_id and cls.paytm_merchant_key):
            raise ValueError(
                "paytm_adapter_mode=live requires paytm_merchant_id and paytm_merchant_key"
            )
        return v

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, v: str) -> str:
        if not v:
            raise ValueError("DATABASE_URL environment variable is required")
        return v

    @field_validator("jwt_secret_key")
    @classmethod
    def _validate_jwt_secret_key(cls, v: str, info: object) -> str:
        if not v and getattr(info, "data", {}).get("environment") == "production":
            raise ValueError("JWT_SECRET_KEY environment variable is required in production")
        return v
