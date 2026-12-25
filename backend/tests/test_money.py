from __future__ import annotations

from decimal import Decimal

import pytest

from backend.app.money import (
    InvalidMoneyError,
    MissingFinancialValueError,
    difference_money,
    format_inr,
    parse_inr,
    require_money,
    round_money,
    sum_money,
)


def test_parse_indian_formatted_amounts() -> None:
    assert parse_inr("₹1,00,000.50") == Decimal("100000.50")
    assert parse_inr("Rs. 1,140") == Decimal("1140")
    assert parse_inr("1140") == Decimal("1140")
    assert parse_inr(1140) == Decimal("1140")
    assert parse_inr(Decimal("99.9")) == Decimal("99.9")


def test_missing_values_raise_never_zero() -> None:
    for missing in (None, "", "   ", "₹"):
        with pytest.raises(MissingFinancialValueError):
            require_money(missing)
    with pytest.raises(MissingFinancialValueError):
        sum_money([])
    with pytest.raises(MissingFinancialValueError):
        sum_money(["100", None])


def test_invalid_and_float_values_rejected() -> None:
    with pytest.raises(InvalidMoneyError):
        parse_inr("not-a-number")
    with pytest.raises(TypeError):
        parse_inr(10.5)  # floats are never authoritative money
    with pytest.raises(TypeError):
        parse_inr(True)


def test_rounding_half_up_to_paise() -> None:
    assert round_money("2.005") == Decimal("2.01")
    assert round_money("2.004") == Decimal("2.00")
    assert round_money(Decimal("1100.555")) == Decimal("1100.56")


def test_sum_and_difference() -> None:
    assert sum_money(["₹1,140", "320.50", 100]) == Decimal("1560.50")
    assert difference_money("1420", "1100") == Decimal("320.00")
    with pytest.raises(MissingFinancialValueError):
        difference_money("1420", None)


def test_format_inr_indian_grouping() -> None:
    assert format_inr("100") == "₹100.00"
    assert format_inr("1140") == "₹1,140.00"
    assert format_inr("100000") == "₹1,00,000.00"
    assert format_inr("1234567.89") == "₹12,34,567.89"
    assert format_inr("-500") == "-₹500.00"
