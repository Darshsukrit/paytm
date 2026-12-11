"""Domain unit tests — IdempotencyKey value object.

Tests validation regex (16-64 chars, alphanumeric with _ and -).
"""

import pytest

from rakshak_verify.domain.value_objects.idempotency_key import IdempotencyKey


class TestIdempotencyKeyValidation:
    def test_valid_16_chars(self):
        k = IdempotencyKey("a" * 16)
        assert k.key == "a" * 16

    def test_valid_64_chars(self):
        k = IdempotencyKey("a" * 64)
        assert k.key == "a" * 64

    def test_valid_mixed_chars(self):
        k = IdempotencyKey("abc-123_DEF_456-ghi")
        assert k.key == "abc-123_DEF_456-ghi"

    def test_too_short_raises(self):
        with pytest.raises(ValueError):
            IdempotencyKey("short")  # 5 chars

    def test_too_long_raises(self):
        with pytest.raises(ValueError):
            IdempotencyKey("a" * 65)

    def test_invalid_char_raises(self):
        with pytest.raises(ValueError):
            IdempotencyKey("abc!@#def")  # ! @ # not allowed

    def test_space_raises(self):
        with pytest.raises(ValueError):
            IdempotencyKey("abc def ghi jkl")  # spaces not allowed

    def test_empty_raises(self):
        with pytest.raises(ValueError):
            IdempotencyKey("")

    def test_15_chars_raises(self):
        with pytest.raises(ValueError):
            IdempotencyKey("a" * 15)

    def test_hash_and_eq(self):
        a = IdempotencyKey("key-12345678901234")
        b = IdempotencyKey("key-12345678901234")
        c = IdempotencyKey("key-12345678901235")
        assert a == b
        assert hash(a) == hash(b)
        assert a != c
