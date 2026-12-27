from datetime import date

import pytest

from backend.app.subscriptions.engine import analyze
from backend.app.subscriptions.schemas import Statement, Transaction


def history(dates, name="NETFLIX"):
    return [Statement(start=d, end=d, transactions=[
        Transaction(date=d, merchant=name, narration=name, amount="100.01",
                    document_id=d, excerpt=name, direction="debit")
    ]) for d in dates.split()]


@pytest.mark.parametrize("dates,frequency,next_date,annual", [
    ("2024-01-31 2024-02-29 2024-03-31", "monthly", "2024-04-30", "1200.12"),
    ("2023-11-30 2023-12-31 2024-01-31", "monthly", "2024-02-29", "1200.12"),
    ("2025-01-09 2025-02-11 2025-03-10", "monthly", "2025-04-10", "1200.12"),
    ("2025-01-10 2025-02-10 2025-03-08", "monthly", "2025-04-10", "1200.12"),
    ("2025-01-10 2025-02-10 2025-04-10", "monthly", "2025-05-10", "1200.12"),
    ("2024-08-31 2024-11-30 2025-02-28", "quarterly", "2025-05-31", "400.04"),
    ("2021-02-28 2022-02-28 2023-02-28", "annual", "2024-02-29", "100.01"),
])
def test_calendar(dates, frequency, next_date, annual):
    result = analyze(history(dates))
    record, = result.candidates
    assert record.frequency == frequency and record.confidence == "strong"
    assert record.renewal.estimated_date.isoformat() == next_date
    assert str(result.projected_annual) == annual


@pytest.mark.parametrize("count,confidence", [(1, "insufficient"), (2, "possible")])
def test_short_history(count, confidence):
    result = analyze(history("2025-01-10 2025-02-10")[:count])
    record, = result.candidates
    assert record.confidence == confidence and record.renewal is None
    assert result.likely_count == 0


def test_reference_and_round_once():
    dates = "2022-01-10 2023-01-10 2024-01-10"
    result = analyze(history(dates) + history(dates, "Spotify"), date(2025, 2, 1))
    assert str(result.normalized_monthly) == "16.67"
    assert result.candidates[0].renewal.estimated_date == date(2026, 1, 10)
    assert analyze(history(dates), date(2023, 2, 1)).likely_count == 0


def test_covered_gap_reduces_confidence():
    periods = history("2025-01-10 2025-02-10 2025-04-10")
    periods.append(Statement(start="2025-03-01", end="2025-03-31", transactions=[]))
    assert analyze(periods).candidates[0].confidence == "possible"


def test_configurable_date_window():
    periods = history("2025-01-10 2025-02-14 2025-03-10")
    assert analyze(periods).likely_count == 0
    assert analyze(periods, tolerance_days=4).likely_count == 1
