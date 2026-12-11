"""Domain unit tests — Money value object.

Tests integer paise arithmetic, validation, and immutability.
"""

import pytest

from rakshak_verify.domain.value_objects.money import Money


class TestMoneyCreation:
    def test_valid_paise(self):
        m = Money(paise=1000)
        assert m.paise == 1000

    def test_zero_paise(self):
        m = Money(paise=0)
        assert m.paise == 0

    def test_negative_paise_raises(self):
        with pytest.raises(ValueError):
            Money(paise=-1)

    def test_non_int_raises(self):
        with pytest.raises(TypeError):
            Money(paise=10.5)  # type: ignore[arg-type]

    def test_string_raises(self):
        with pytest.raises(TypeError):
            Money(paise="1000")  # type: ignore[arg-type]


class TestMoneyArithmetic:
    def test_add(self):
        a = Money(paise=1000)
        b = Money(paise=500)
        assert (a + b).paise == 1500

    def test_sub(self):
        a = Money(paise=1000)
        b = Money(paise=300)
        assert (a - b).paise == 700

    def test_sub_result_can_be_zero(self):
        a = Money(paise=500)
        b = Money(paise=500)
        assert (a - b).paise == 0


class TestMoneyEquality:
    def test_equal(self):
        assert Money(paise=1000) == Money(paise=1000)

    def test_not_equal(self):
        assert Money(paise=1000) != Money(paise=2000)

    def test_not_equal_to_non_money(self):
        assert Money(paise=1000) != 1000

    def test_hash(self):
        assert hash(Money(paise=1000)) == hash(Money(paise=1000))
        assert hash(Money(paise=1000)) != hash(Money(paise=2000))


class TestMoneyRupees:
    def test_rupees_formatting(self):
        assert Money(paise=1000).rupees == "10.00"
        assert Money(paise=50).rupees == "0.50"
        assert Money(paise=1).rupees == "0.01"
        assert Money(paise=12345).rupees == "123.45"
