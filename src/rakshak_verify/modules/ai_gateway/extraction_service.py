"""AI extraction application service — orchestrates evidence retrieval,
validation, image quality checks, Gemini extraction, and strict schema validation.

Never issues VERIFIED or performs financial reconciliation.
"""

from __future__ import annotations

import hashlib
import logging
import re
import uuid
from typing import Optional

from rakshak_verify.api.schemas.ai_extraction import (
    ExtractionFailureCategory,
    ExtractionMetadata,
    ExtractionOutcome,
    ExtractionStatus,
    MalformedExtractionError,
)
from rakshak_verify.domain.services.ai_provider_protocol import (
    AIAuthError,
    AIConfigurationError,
    AIEmptyResponseError,
    AIExtractionProviderProtocol,
    AIRateLimitError,
    AITimeoutError,
    AIUnavailableError,
)
from rakshak_verify.domain.services.extraction_validator import ExtractionValidator
from rakshak_verify.domain.services.image_quality import (
    assess_evidence_quality,
    validate_and_detect_evidence,
)
from rakshak_verify.domain.services.storage_adapter import StorageAdapter
from rakshak_verify.infrastructure.config.ai_settings import AISettings

try:
    from rakshak_verify.domain.services.evidence_validator import validate_evidence_file
except ImportError:
    validate_evidence_file = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class AIExtractionService:
    """Orchestrates safe, untrusted field extraction from stored evidence."""

    def __init__(
        self,
        storage: StorageAdapter,
        provider: AIExtractionProviderProtocol,
        settings: AISettings,
        max_file_size_bytes: int = 10 * 1024 * 1024,
    ) -> None:
        self._storage = storage
        self._provider = provider
        self._settings = settings
        self._max_file_size_bytes = max_file_size_bytes

    async def extract_from_storage(
        self,
        storage_id: str,
        merchant_id: str,
        evidence_id: str,
        case_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> ExtractionOutcome:
        """Retrieve evidence from private storage and run validated extraction."""
        corr_id = correlation_id or uuid.uuid4().hex

        def _fail(
            status: ExtractionStatus,
            category: ExtractionFailureCategory,
            detail: str,
            sha256: str = "",
            model_ver: Optional[str] = None,
        ) -> ExtractionOutcome:
            return ExtractionOutcome(
                metadata=ExtractionMetadata(
                    extraction_status=status,
                    provider=self._provider.provider_name,
                    model_version=model_ver,
                    evidence_id=evidence_id,
                    evidence_sha256=sha256,
                    schema_valid=False,
                    failure_category=category,
                    correlation_id=corr_id,
                    case_id=case_id,
                    error_detail=detail[:500],
                ),
                result=None,
                untrusted=True,
            )

        # 1. Reject unsafe storage references / path traversal
        if not _SAFE_ID_RE.match(storage_id) or not _SAFE_ID_RE.match(merchant_id):
            return _fail(
                ExtractionStatus.UNSUPPORTED_FILE,
                ExtractionFailureCategory.STORAGE_ACCESS,
                "Unsafe storage_id or merchant_id reference rejected",
            )

        # 2. Retrieve evidence from merchant-scoped private storage
        try:
            content, _ = await self._storage.download(
                storage_id=storage_id,
                merchant_id=merchant_id,
            )
        except FileNotFoundError:
            return _fail(
                ExtractionStatus.CORRUPT_EVIDENCE,
                ExtractionFailureCategory.STORAGE_ACCESS,
                "Evidence object not found for merchant",
            )
        except PermissionError:
            return _fail(
                ExtractionStatus.CORRUPT_EVIDENCE,
                ExtractionFailureCategory.STORAGE_ACCESS,
                "Merchant not authorized for evidence object",
            )
        except Exception:
            logger.exception("Unexpected storage error correlation_id=%s", corr_id)
            return _fail(
                ExtractionStatus.INTERNAL_ERROR,
                ExtractionFailureCategory.STORAGE_ACCESS,
                "Failed to retrieve evidence from storage",
            )

        evidence_sha256 = hashlib.sha256(content).hexdigest()

        # 3. Validate file size, magic bytes, and structure
        if validate_evidence_file is not None:
            val_result = validate_evidence_file(
                filename=storage_id,
                content=content,
                max_size=self._max_file_size_bytes,
                allowed_mimes=["image/jpeg", "image/png", "image/gif", "application/pdf"],
            )
            if not val_result.valid:
                reason = val_result.reason or "VALIDATION_FAILED"
                if reason in ("UNSUPPORTED_CONTENT_TYPE", "INVALID_MIME_TYPE"):
                    return _fail(
                        ExtractionStatus.UNSUPPORTED_FILE,
                        ExtractionFailureCategory.UNSUPPORTED_FILE,
                        str(val_result.details.get("message", reason)),
                        sha256=evidence_sha256,
                    )
                return _fail(
                    ExtractionStatus.CORRUPT_EVIDENCE,
                    ExtractionFailureCategory.CORRUPT_EVIDENCE,
                    str(val_result.details.get("message", reason)),
                    sha256=evidence_sha256,
                )
            detected_mime = str(val_result.details.get("detected_mime", ""))
        else:
            detected_mime, err_code, err_msg = validate_and_detect_evidence(
                content=content,
                max_size=self._max_file_size_bytes,
            )
            if err_code is not None or detected_mime is None:
                if err_code == "UNSUPPORTED_CONTENT_TYPE":
                    return _fail(
                        ExtractionStatus.UNSUPPORTED_FILE,
                        ExtractionFailureCategory.UNSUPPORTED_FILE,
                        err_msg or "Unsupported content type",
                        sha256=evidence_sha256,
                    )
                return _fail(
                    ExtractionStatus.CORRUPT_EVIDENCE,
                    ExtractionFailureCategory.CORRUPT_EVIDENCE,
                    err_msg or "Invalid evidence file",
                    sha256=evidence_sha256,
                )

        # 4. Assess image quality & dimensions
        quality = assess_evidence_quality(
            content=content,
            detected_mime=detected_mime,
            min_width=self._settings.min_image_width,
            min_height=self._settings.min_image_height,
        )
        if not quality.usable:
            if quality.reason_code == "LOW_QUALITY_IMAGE":
                return _fail(
                    ExtractionStatus.LOW_QUALITY,
                    ExtractionFailureCategory.LOW_QUALITY_IMAGE,
                    quality.detail or "Image resolution below minimum threshold",
                    sha256=evidence_sha256,
                )
            return _fail(
                ExtractionStatus.CORRUPT_EVIDENCE,
                ExtractionFailureCategory.CORRUPT_EVIDENCE,
                quality.detail or "Evidence failed structural quality check",
                sha256=evidence_sha256,
            )

        # 5. Call Gemini provider adapter
        try:
            raw = await self._provider.extract_raw(
                content=content,
                mime_type=detected_mime,
                correlation_id=corr_id,
            )
        except AIConfigurationError as exc:
            return _fail(
                ExtractionStatus.NOT_CONFIGURED,
                ExtractionFailureCategory.CONFIGURATION,
                str(exc),
                sha256=evidence_sha256,
            )
        except AIAuthError as exc:
            return _fail(
                ExtractionStatus.NOT_CONFIGURED,
                ExtractionFailureCategory.CONFIGURATION,
                str(exc),
                sha256=evidence_sha256,
            )
        except AITimeoutError as exc:
            return _fail(
                ExtractionStatus.TIMEOUT,
                ExtractionFailureCategory.TIMEOUT,
                str(exc),
                sha256=evidence_sha256,
                model_ver=self._provider.model_version,
            )
        except AIRateLimitError as exc:
            return _fail(
                ExtractionStatus.RATE_LIMITED,
                ExtractionFailureCategory.RATE_LIMIT,
                str(exc),
                sha256=evidence_sha256,
                model_ver=self._provider.model_version,
            )
        except AIEmptyResponseError as exc:
            return _fail(
                ExtractionStatus.MALFORMED,
                ExtractionFailureCategory.EMPTY_RESPONSE,
                str(exc),
                sha256=evidence_sha256,
                model_ver=self._provider.model_version,
            )
        except AIUnavailableError as exc:
            return _fail(
                ExtractionStatus.PROVIDER_ERROR,
                ExtractionFailureCategory.PROVIDER_OUTAGE,
                str(exc),
                sha256=evidence_sha256,
                model_ver=self._provider.model_version,
            )
        except Exception:
            logger.exception("Unexpected AI provider error correlation_id=%s", corr_id)
            return _fail(
                ExtractionStatus.INTERNAL_ERROR,
                ExtractionFailureCategory.INTERNAL,
                "Unexpected internal AI extraction error",
                sha256=evidence_sha256,
                model_ver=self._provider.model_version,
            )

        # 6. Parse and validate strict schema
        try:
            result, is_complete = ExtractionValidator.parse_and_validate_raw_json(
                raw_text=raw.raw_text,
                evidence_id=evidence_id,
                model_name=raw.model_version,
                provider_id=raw.provider,
            )
        except MalformedExtractionError as exc:
            return _fail(
                ExtractionStatus.MALFORMED,
                ExtractionFailureCategory.SCHEMA_VALIDATION,
                exc.reason,
                sha256=evidence_sha256,
                model_ver=raw.model_version,
            )

        # 7. Check if model explicitly reported unreadable evidence — discard any hallucinated fields
        if result.raw_output and result.raw_output.get("is_unreadable") is True:
            reason = str(
                result.raw_output.get("unreadable_reason")
                or "Evidence image reported as unreadable"
            )
            return ExtractionOutcome(
                metadata=ExtractionMetadata(
                    extraction_status=ExtractionStatus.LOW_QUALITY,
                    provider=raw.provider,
                    model_version=raw.model_version,
                    evidence_id=evidence_id,
                    evidence_sha256=evidence_sha256,
                    schema_valid=True,
                    failure_category=ExtractionFailureCategory.LOW_QUALITY_IMAGE,
                    correlation_id=corr_id,
                    case_id=case_id,
                    error_detail=reason[:500],
                ),
                result=None,
                untrusted=True,
            )

        final_status = (
            ExtractionStatus.EXTRACTED if is_complete else ExtractionStatus.INCOMPLETE
        )
        failure_cat = (
            ExtractionFailureCategory.NONE
            if is_complete
            else ExtractionFailureCategory.INCOMPLETE_FIELDS
        )

        return ExtractionOutcome(
            metadata=ExtractionMetadata(
                extraction_status=final_status,
                provider=raw.provider,
                model_version=raw.model_version,
                evidence_id=evidence_id,
                evidence_sha256=evidence_sha256,
                schema_valid=True,
                failure_category=failure_cat,
                correlation_id=corr_id,
                case_id=case_id,
            ),
            result=result,
            untrusted=True,
        )
