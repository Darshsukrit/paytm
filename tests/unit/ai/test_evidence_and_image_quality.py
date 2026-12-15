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


def make_minimal_gif(width: int, height: int, truncated: bool = False) -> bytes:
    header = b"GIF89a" + struct.pack("<HH", width, height) + b"\x00\x00\x00"
    return header if truncated else header + b"\x3b"


class TestEvidenceAndImageQuality:
    def test_valid_png_passes_validation_and_quality(self) -> None:
        png = make_minimal_png(1080, 1920)
        mime, err, _ = validate_and_detect_evidence(png)
        assert err is None and mime == "image/png"
        quality = assess_evidence_quality(png, "image/png", 100, 100)
        assert quality.usable is True
        assert quality.width == 1080
        assert quality.height == 1920

    def test_valid_jpeg_passes_quality(self) -> None:
        jpg = make_minimal_jpeg(1080, 1920)
        mime, err, _ = validate_and_detect_evidence(jpg)
        assert err is None and mime == "image/jpeg"
        quality = assess_evidence_quality(jpg, "image/jpeg", 100, 100)
        assert quality.usable is True
        assert quality.width == 1080
        assert quality.height == 1920

    def test_valid_gif_and_pdf_with_trailing_whitespace_pass(self) -> None:
        gif = make_minimal_gif(400, 400)
        assert assess_evidence_quality(gif, "image/gif", 100, 100).usable is True

        pdf = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF\n" + b" " * 120
        assert assess_evidence_quality(pdf, "application/pdf").usable is True

    def test_low_resolution_rejected(self) -> None:
        tiny_png = make_minimal_png(32, 32)
        quality = assess_evidence_quality(tiny_png, "image/png", 100, 100)
        assert quality.usable is False
        assert quality.reason_code == "LOW_QUALITY_IMAGE"

    def test_truncated_and_zero_dimension_images_rejected(self) -> None:
        assert assess_evidence_quality(make_minimal_png(400, 400, truncated=True), "image/png").reason_code == "CORRUPT_EVIDENCE"
        assert assess_evidence_quality(make_minimal_jpeg(400, 400, truncated=True), "image/jpeg").reason_code == "CORRUPT_EVIDENCE"
        assert assess_evidence_quality(make_minimal_gif(400, 400, truncated=True), "image/gif").reason_code == "CORRUPT_EVIDENCE"
        assert assess_evidence_quality(make_minimal_jpeg(0, 400), "image/jpeg").reason_code == "CORRUPT_EVIDENCE"
        assert assess_evidence_quality(make_minimal_gif(400, 0), "image/gif").reason_code == "CORRUPT_EVIDENCE"

    def test_pixel_bomb_dimensions_rejected_for_png_jpeg_and_gif(self) -> None:
        assert assess_evidence_quality(make_minimal_png(25000, 25000), "image/png").reason_code == "CORRUPT_EVIDENCE"
        assert assess_evidence_quality(make_minimal_jpeg(15000, 15000), "image/jpeg").reason_code == "CORRUPT_EVIDENCE"
        assert assess_evidence_quality(make_minimal_gif(15000, 15000), "image/gif").reason_code == "CORRUPT_EVIDENCE"

    def test_oversized_payload_and_jpeg_marker_flood_rejected(self) -> None:
        oversized = make_minimal_png(400, 400)
        assert assess_evidence_quality(oversized, "image/png", max_size=10).reason_code == "CORRUPT_EVIDENCE"

        flood_jpeg = b"\xff\xd8" + (b"\xff\x00" * 5000) + b"\xff\xd9"
        assert assess_evidence_quality(flood_jpeg, "image/jpeg").reason_code == "CORRUPT_EVIDENCE"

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
