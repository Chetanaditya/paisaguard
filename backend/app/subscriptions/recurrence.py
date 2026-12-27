from calendar import monthrange
from datetime import date, timedelta
from statistics import median_low

from .schemas import RenewalEstimate, Statement, Transaction

INTERVALS = {"monthly": 1, "quarterly": 3, "annual": 12}


def month(d: date) -> int:
    return d.year * 12 + d.month - 1


def scheduled(index: int, day: int) -> date:
    year, offset = divmod(index, 12)
    return date(year, offset + 1, min(day, monthrange(year, offset + 1)[1]))


def detect(rows: list[Transaction], periods: tuple[Statement, ...],
           reference: date, tolerance: int):
    """Fit one calendar schedule, allowing gaps outside statement coverage."""
    if not 0 <= tolerance <= 10:
        raise ValueError("Expected date tolerance from 0 to 10 days")
    if len(rows) < 2:
        return None, "insufficient", None
    dates = [t.date for t in rows]
    anchor = median_low([31 if d == scheduled(month(d), 31) else d.day for d in dates])
    # A month-end debit can post in the first days of the next month.
    indexes = [min(range(month(d) - 1, month(d) + 2),
                   key=lambda i: abs((scheduled(i, anchor) - d).days)) for d in dates]
    if len(set(indexes)) != len(rows) or any(
        abs((scheduled(i, anchor) - d).days) > tolerance for i, d in zip(indexes, dates)
    ):
        return None, "insufficient", None

    amounts = [t.amount for t in rows]
    changes = sum(a != b for a, b in zip(amounts, amounts[1:]))
    stable = changes <= max(1, len(rows) // 3)
    for frequency, step in reversed(INTERVALS.items()):
        if any((i - indexes[0]) % step for i in indexes):
            continue
        if not any(b - a == step for a, b in zip(indexes, indexes[1:])):
            continue
        covered_miss = False
        index = indexes[0] + step
        observed = set(indexes)
        while index <= indexes[-1] or scheduled(index, anchor) <= reference:
            due = scheduled(index, anchor)
            if index not in observed and due + timedelta(days=tolerance) <= reference:
                if any(s.start <= due <= s.end for s in periods):
                    covered_miss = True
            index += step
        strong = len(rows) >= 3 and stable and not covered_miss
        renewal = RenewalEstimate(estimated_date=scheduled(index, anchor)) if strong else None
        return frequency, "strong" if strong else "possible", renewal
    return None, "insufficient", None
