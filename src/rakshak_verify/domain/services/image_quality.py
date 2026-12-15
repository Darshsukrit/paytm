"""Image quality and structural integrity assessment for uploaded evidence.

Validates image dimensions, minimum resolution, and container completeness
without relying on browser-supplied metadata or external binary dependencies.
Never fabricates readability scores.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True, slots=True)
class ImageQualityReport:
    """Result of deterministic image quality & decode validation."""

    usable: bool
    width: Optional[int] = None
    height: Optional[int] = None
    reason_code: Optional[str] = None
    detail: Optional[str] = None


def validate_and_detect_evidence(
    content: bytes,
    max_size: int = 10 * 1024 * 1024,
) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """Fallback magic-byte & size validator when python-magic is unavailable."""
    if len(content) == 0:
        return None, "EMPTY_FILE", "File is empty"
    if len(content) > max_size:
        return None, "FILE_TOO_LARGE", f"File exceeds {max_size // (1024 * 1024)} MiB limit"
    if len(content) < 20:
        return None, "FILE_TOO_SHORT", "File appears truncated or corrupted"

    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", None, None
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", None, None
    if content.startswith(b"GIF87a") or content.startswith(b"GIF89a"):
        return "image/gif", None, None
    if content.startswith(b"%PDF-"):
        return "application/pdf", None, None
    return None, "UNSUPPORTED_CONTENT_TYPE", "Could not determine content type from file bytes"


def assess_evidence_quality(
    content: bytes,
    detected_mime: str,
    min_width: int = 100,
    min_height: int = 100,
) -> ImageQualityReport:
    """Assess structural integrity and minimum resolution of evidence bytes."""
    if detected_mime == "image/png":
        return _assess_png(content, min_width, min_height)
    if detected_mime == "image/jpeg":
        return _assess_jpeg(content, min_width, min_height)
    if detected_mime == "image/gif":
        return _assess_gif(content, min_width, min_height)
    if detected_mime == "application/pdf":
        return _assess_pdf(content)
    return ImageQualityReport(
        usable=False,
        reason_code="UNSUPPORTED_FILE",
        detail=f"Unsupported evidence MIME type: {detected_mime}",
    )


def _assess_png(content: bytes, min_width: int, min_height: int) -> ImageQualityReport:
    if len(content) < 24 or not content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ImageQualityReport(
            usable=False,
            reason_code="CORRUPT_EVIDENCE",
            detail="PNG header is invalid or truncated",
        )
    if content[12:16] != b"IHDR":
        return ImageQualityReport(
            usable=False,
            reason_code="CORRUPT_EVIDENCE",
            detail="PNG missing IHDR chunk at expected offset",
        )
    if b"IEND" not in content[-16:]:
        return ImageQualityReport(
            usable=False,
            reason_code="CORRUPT_EVIDENCE",
            detail="PNG missing IEND trailer (truncated file)",
        )
    width, height = struct.unpack(">II", content[16:24])
    if width <= 0 or height <= 0:
        return ImageQualityReport(
            usable=False,
            width=width,
            height=height,
            reason_code="CORRUPT_EVIDENCE",
            detail="PNG has non-positive dimensions",
        )
    if width < min_width or height < min_height:
        return ImageQualityReport(
            usable=False,
            width=width,
            height=height,
            reason_code="LOW_QUALITY_IMAGE",
            detail=f"Image resolution {width}x{height} is below minimum {min_width}x{min_height}",
        )
    return ImageQualityReport(usable=True, width=width, height=height)


def _assess_jpeg(content: bytes, min_width: int, min_height: int) -> ImageQualityReport:
    if not content.startswith(b"\xff\xd8") or b"\xff\xd9" not in content[-16:]:
        return ImageQualityReport(
            usable=False,
            reason_code="CORRUPT_EVIDENCE",
            detail="JPEG missing SOI/EOI markers (corrupt or truncated)",
        )

    idx = 2
    size = len(content)
    while idx + 4 < size:
        if content[idx] != 0xFF:
            idx += 1
            continue
        marker = content[idx + 1]
        # Skip padding 0xFF bytes and standalone RST/SOI/EOI markers
        if marker == 0xFF:
            idx += 1
            continue
        if marker in (0xD8, 0xD9, 0x00) or (0xD0 <= marker <= 0xD7):
            idx += 2
            continue
        if idx + 4 > size:
            break
        seg_len = struct.unpack(">H", content[idx + 2 : idx + 4])[0]
        if seg_len < 2 or idx + 2 + seg_len > size:
            break
        # SOF0..SOF3, SOF5..SOF7, SOF9..SOF11, SOF13..SOF15
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            if idx + 9 <= size:
                height, width = struct.unpack(">HH", content[idx + 5 : idx + 9])
                if width <= 0 or height <= 0:
                    return ImageQualityReport(
                        usable=False,
                        width=width,
                        height=height,
                        reason_code="CORRUPT_EVIDENCE",
                        detail="JPEG has non-positive dimensions",
                    )
                if width < min_width or height < min_height:
                    return ImageQualityReport(
                        usable=False,
                        width=width,
                        height=height,
                        reason_code="LOW_QUALITY_IMAGE",
                        detail=f"Image resolution {width}x{height} is below minimum {min_width}x{min_height}",
                    )
                return ImageQualityReport(usable=True, width=width, height=height)
        idx += 2 + seg_len

    return ImageQualityReport(
        usable=False,
        reason_code="CORRUPT_EVIDENCE",
        detail="Unable to decode JPEG SOF dimensions",
    )


def _assess_gif(content: bytes, min_width: int, min_height: int) -> ImageQualityReport:
    if len(content) < 10 or not (content.startswith(b"GIF87a") or content.startswith(b"GIF89a")):
        return ImageQualityReport(
            usable=False,
            reason_code="CORRUPT_EVIDENCE",
            detail="Invalid GIF header",
        )
    if not content.endswith(b"\x3b"):
        return ImageQualityReport(
            usable=False,
            reason_code="CORRUPT_EVIDENCE",
            detail="Truncated GIF missing trailer",
        )
    width, height = struct.unpack("<HH", content[6:10])
    if width <= 0 or height <= 0:
        return ImageQualityReport(
            usable=False,
            width=width,
            height=height,
            reason_code="CORRUPT_EVIDENCE",
            detail="GIF has non-positive dimensions",
        )
    if width < min_width or height < min_height:
        return ImageQualityReport(
            usable=False,
            width=width,
            height=height,
            reason_code="LOW_QUALITY_IMAGE",
            detail=f"Image resolution {width}x{height} is below minimum {min_width}x{min_height}",
        )
    return ImageQualityReport(usable=True, width=width, height=height)


def _assess_pdf(content: bytes) -> ImageQualityReport:
    if not content.startswith(b"%PDF-") or b"%%EOF" not in content[-64:]:
        return ImageQualityReport(
            usable=False,
            reason_code="CORRUPT_EVIDENCE",
            detail="PDF missing header or %%EOF trailer",
        )
    return ImageQualityReport(usable=True)
