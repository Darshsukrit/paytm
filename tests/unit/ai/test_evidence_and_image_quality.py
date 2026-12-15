"""Unit tests for evidence validation and image quality checks."""

from __future__ import annotations

import struct

from rakshak_verify.domain.services.image_quality import (
    assess_evidence_quality,
    validate_and_detect_evidence,
)


def make_minimal_png(width: int, height: int, truncated: bool = False) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    ihdr = struct.pack(">I", len(ihdr_data)) + b"IHDR" + ihdr_data + b"\x00\x00\x00\x00"
    if truncated:
        return sig + ihdr
    iend = struct.pack(">I", 0) + b"IEND" + b"\xae\x42\x60\x82"
    return sig + ihdr + iend


def make_minimal_jpeg(width: int, height: int, truncated: bool = False) -> bytes:
    soi = b"\xff\xd8"
    sof0_body = struct.pack(">BHHB", 8, height, width, 3) + b"\x01\x11\x00\x02\x11\x00\x03\x11\x00"
    sof0 = b"\xff\xc0" + struct.pack(">H", len(sof0_body) + 2) + sof0_body
    if truncated:
        return soi + sof0
    return soi + sof0 + b"\xff\xd9"


class TestEvidenceAndImageQuality:
    def test_valid_png_passes_validation_and_quality(self) -> None:
        png = make_minimal_png(640, 480)
        mime, err, _ = validate_and_detect_evidence(png)
        assert err is None and mime == "image/png"
        quality = assess_evidence_quality(png, "image/png", 100, 100)
        assert quality.usable is True
        assert quality.width == 640
        assert quality.height == 480

    def test_valid_jpeg_passes_quality(self) -> None:
        jpg = make_minimal_jpeg(800, 600)
        mime, err, _ = validate_and_detect_evidence(jpg)
        assert err is None and mime == "image/jpeg"
        quality = assess_evidence_quality(jpg, "image/jpeg", 100, 100)
        assert quality.usable is True
        assert quality.width == 800
        assert quality.height == 600

    def test_low_resolution_png_rejected(self) -> None:
        tiny_png = make_minimal_png(32, 32)
        quality = assess_evidence_quality(tiny_png, "image/png", 100, 100)
        assert quality.usable is False
        assert quality.reason_code == "LOW_QUALITY_IMAGE"

    def test_truncated_png_and_jpeg_rejected(self) -> None:
        bad_png = make_minimal_png(400, 400, truncated=True)
        q_png = assess_evidence_quality(bad_png, "image/png")
        assert q_png.usable is False
        assert q_png.reason_code == "CORRUPT_EVIDENCE"

        bad_jpg = make_minimal_jpeg(400, 400, truncated=True)
        q_jpg = assess_evidence_quality(bad_jpg, "image/jpeg")
        assert q_jpg.usable is False
        assert q_jpg.reason_code == "CORRUPT_EVIDENCE"

        zero_jpg = make_minimal_jpeg(0, 400, truncated=False)
        q_zero = assess_evidence_quality(zero_jpg, "image/jpeg")
        assert q_zero.usable is False
        assert q_zero.reason_code == "CORRUPT_EVIDENCE"

    def test_empty_oversized_and_unsupported_files_rejected(self) -> None:
        assert validate_and_detect_evidence(b"")[1] == "EMPTY_FILE"
        assert (
            validate_and_detect_evidence(b"\x89PNG\r\n\x1a\n" + b"0" * 50, max_size=20)[1]
            == "FILE_TOO_LARGE"
        )
        assert (
            validate_and_detect_evidence(b"MZ" + b"\x00" * 30)[1]
            == "UNSUPPORTED_CONTENT_TYPE"
        )
