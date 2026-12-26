"""Deterministic INR monetary utilities.

Authoritative calculations use :class:`decimal.Decimal` only. Floats are
rejected at the boundary, and missing values are never silently treated
as zero.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
# "■" covers currency-glyph corruption seen in extracted document text
# (OCR/extraction pipelines sometimes emit a placeholder glyph for ₹).
_PREFIXES = ("₹", "■", "rs.", "rs", "inr")


class MissingFinancialValueError(ValueError):
    """A required monetary value was absent. It is never assumed to be zero."""


class InvalidMoneyError(ValueError):
    """A monetary value was present but could not be interpreted."""


def parse_inr(value: object, *, field: str = "amount") -> Decimal:
    """Parse an INR amount from int/str/Decimal into a finite Decimal.

    Raises:
        TypeError: for float/bool/unsupported types.
        MissingFinancialValueError: for None or empty strings.
        InvalidMoneyError: for unparseable or non-finite values.
    """
    if isinstance(value, bool):
        raise TypeError(f"{field}: boolean is not a valid monetary value")
    if isinstance(value, float):
        raise TypeError(
            f"{field}: float is not allowed for authoritative money calculations; "
            "pass str, int or Decimal"
        )
    if value is None:
        raise MissingFinancialValueError(f"{field}: monetary value is missing")
    if isinstance(value, Decimal):
        amount = value
    elif isinstance(value, int):
        amount = Decimal(value)
    elif isinstance(value, str):
        text = value.strip()
        lowered = text.lower()
        for prefix in _PREFIXES:
            if lowered.startswith(prefix):
                text = text[len(prefix):].strip()
                break
        text = text.replace(",", "").replace(" ", "")
        if not text:
            raise MissingFinancialValueError(f"{field}: monetary value is missing")
        try:
            amount = Decimal(text)
        except InvalidOperation as exc:
            raise InvalidMoneyError(f"{field}: invalid monetary value {value!r}") from exc
    else:
        raise TypeError(f"{field}: unsupported monetary type {type(value).__name__}")
    if not amount.is_finite():
        raise InvalidMoneyError(f"{field}: monetary value must be finite")
    return amount


def require_money(value: object, *, field: str = "amount") -> Decimal:
    """Parse a monetary value that must be present (never defaults to zero)."""
    return parse_inr(value, field=field)


def round_money(amount: object, *, field: str = "amount") -> Decimal:
    """Round to paise (2 decimal places), half-up."""
    return parse_inr(amount, field=field).quantize(CENT, rounding=ROUND_HALF_UP)


def sum_money(values: Iterable[object], *, field: str = "amounts") -> Decimal:
    """Sum present monetary values. Empty input or any missing value raises."""
    items = list(values)
    if not items:
        raise MissingFinancialValueError(f"{field}: at least one value is required")
    total = sum(
        (require_money(item, field=f"{field}[{index}]") for index, item in enumerate(items)),
        Decimal("0"),
    )
    return round_money(total, field=field)


def difference_money(a: object, b: object, *, field: str = "difference") -> Decimal:
    """Return a - b with both operands required, rounded to paise."""
    return round_money(
        require_money(a, field=f"{field} (first value)")
        - require_money(b, field=f"{field} (second value)"),
        field=field,
    )


def _indian_grouping(digits: str) -> str:
    """Group digits the Indian way: last three, then pairs (12,34,567)."""
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    pairs = []
    while len(head) > 2:
        pairs.append(head[-2:])
        head = head[:-2]
    pairs.append(head)
    return ",".join(reversed(pairs)) + "," + tail


def format_inr(amount: object, *, field: str = "amount") -> str:
    """Format as INR with Indian digit grouping, rounded to paise."""
    value = round_money(amount, field=field)
    sign = "-" if value < 0 else ""
    value = abs(value)
    rupees = int(value)
    paise = int((value - rupees) * 100)
    return f"{sign}₹{_indian_grouping(str(rupees))}.{paise:02d}"
