import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from backend.app.subscriptions.engine import analyze
from backend.app.subscriptions.schemas import Statement, Transaction
from backend.app.subscriptions.simulation import simulate


def series(name="Netflix", amounts=(100, 100, 100), **kwargs):
    return tuple(Transaction(merchant=name, narration=name, amount=a, date=date(2025, i, 2),
                             direction="debit", document_id="bank", excerpt=name, **kwargs)
                 for i, a in enumerate(amounts, 1))


def statement(*rows):
    return Statement(start="2025-01-01", end="2025-03-31", transactions=rows)


def test_primary():
    path = Path(__file__).resolve().parents[2] / "audits/sarvam/fixtures/fixture_c_subscription.json"
    data = json.loads(path.read_text(encoding="utf8"))
    result = analyze(Statement(**s) for s in data["statements"])
    expected = data["ground_truth"]
    assert result.model_dump(mode="json", include=set(expected)) == expected
    assert result.likely_count == 5 and result.total_observed == 6445
    assert result.reference_date == date(2025, 8, 31)
    assert not result.findings.possible_duplicates
    change, = result.findings.observed_changes
    assert change.merchant.key == "canva pro"
    assert (change.previous, change.current, change.difference) == (499, 599, 100)
    assert change.percentage == Decimal("20.04")
    assert change.projected_annual_impact == 1200
    assert change.observed_date == date(2025, 8, 16)
    assert change.sources[0].narration == "CANVA*SUBSCRIPTION"
    savings = simulate(result.candidates, ["entertainment:amazon prime", "software:canva pro"])
    assert (savings.existing_monthly, savings.existing_annual) == (2215, 26580)
    assert (savings.potential_monthly_savings, savings.potential_annual_savings) == (898, 10776)
    assert (savings.revised_monthly, savings.revised_annual) == (1317, 15804)


@pytest.mark.parametrize("name", ["Rent", "EMI", "Water bill", "Electricity", "Amazon shopping",
                                  "Insurance premium", "Personal transfer", "Credit card repayment",
                                  "Grocery Mart", "One-time purchase", "Salary"])
def test_exclusions(name):
    result = analyze([statement(*series(name), *series("Amazon Prime"))])
    assert result.normalized_monthly == 100
    assert result.uncertain_count == 0
    assert not result.findings.possible_duplicates


def test_credits_reversal_and_unknown():
    credits = [t.model_copy(update={"direction": "credit"}) for t in series("Salary credit")]
    refund = series()[0].model_copy(update={"narration": "NETFLIX REFUND"})
    reversal = refund.model_copy(update={"narration": "Netflix reversal"})
    result = analyze([statement(*credits, refund, reversal, *series("New Business"))])
    assert result.uncertain_count == len(result.candidates) == 1
    assert result.projected_annual == 0
    assert not result.findings.possible_duplicates


def test_overlap_and_distinct_debit():
    a, b, c = series("Netflix India")
    b = b.model_copy(update={"transaction_id": "one", "reference": "R1"})
    extra = b.model_copy(update={"transaction_id": "two", "reference": "R2"})
    first = statement(a, b)
    result = analyze([first, first, statement(b.model_copy(update={"document_id": "next"}), extra, c)])
    duplicate, = result.findings.possible_duplicates
    assert duplicate.original == b and duplicate.extra == extra
    assert result.total_observed == 300 and result.normalized_monthly == 100
    assert not result.findings.observed_changes


@pytest.mark.parametrize("prices,percent,impact", [
    ((200, 200, 150), -25, -600), ((0, 0, 50), None, 600),
])
def test_observed_changes(prices, percent, impact):
    result = analyze([statement(*series(amounts=prices))])
    change, = result.findings.observed_changes
    assert change.percentage == percent
    assert change.difference == 50 and result.projected_annual_change == impact


def test_missing_and_corrected_evidence():
    rows = series(amounts=("INR 1.005", None, "1.01"),
                  corrections=[dict(field="merchant", original_value="Netfl1x", corrected_by="owner")])
    result = analyze([statement(*rows)])
    assert rows[0].amount == Decimal("1.01")
    assert result.findings.missing_amounts == (rows[1],)
    assert result.candidates[0].observations[0].corrections[0].original_value == "Netfl1x"
    assert result.likely_count == 0
    with pytest.raises((TypeError, ValueError)):
        series(amounts=(1.1,))


def test_selection_is_pure_and_unique():
    result = analyze([statement(*series("Netflix Autopay"), *series("Rent"))])
    original = result.model_dump()
    key = "entertainment:netflix"
    assert simulate(result.candidates, []).potential_annual_savings == 0
    assert simulate(result.candidates, [key, key]).potential_annual_savings == 1200
    for invalid in ("missing", "non_subscription:rent"):
        with pytest.raises(ValueError):
            simulate(result.candidates, [invalid])
    assert result.model_dump() == original
