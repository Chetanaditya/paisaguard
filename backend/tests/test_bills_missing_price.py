"""Tests for BI-006 and BI-007: missing price handling.

These tests verify that when a price is missing from the agreement,
the system produces appropriate findings and dispute messages.
"""

from __future__ import annotations

from backend.app.bills import BillCharge, build_response
from backend.tests.test_bills_engine import agreement, by_category, invoice


def unpriced_plan():
    return agreement(monthly_plan_charge=None, agreed_charges=[])


def plan_invoice(kind="plan", **changes):
    values = dict(
        line_items=[BillCharge(kind=kind, label="Fiber 100 Mbps plan", amount="799")],
        subtotal="799", tax_amount="143.82", total_payable="942.82",
    )
    return invoice(**{**values, **changes})


def test_exact_bi_mt_006_reproduction() -> None:
    """BI-006: Unknown price scenario.

    When the agreement has no explicit price for a service,
    a finding is generated and the dispute message provides
    a clarification question about the agreed price.
    """
    response = build_response(unpriced_plan(), None, plan_invoice("other"), None)
    s = response.summary
    assert s.expected_subtotal is None
    assert s.expected_tax is None
    assert s.expected_payable_amount is None
    assert s.potentially_disputed_amount is None
    assert s.comparable is False
    assert s.confirmed_arithmetic_overcharge == "0.00"
    # Recognised service, unknown price - not an unexpected charge.
    assert by_category(response, "unexpected_charge") == []
    missing = [f for f in response.findings if f.title.startswith("Agreed price missing")]
    assert len(missing) == 1 and missing[0].kind == "uncertain"
    row = response.charge_comparison[0]
    assert row.status == "amount_unknown"
    assert row.agreed_amount is None
    assert row.difference is None
    # Targeted clarification question, neutral message.
    assert any("confirm the agreed price" in q for q in response.negotiation_questions)
    assert not any("authorization" in q.lower() or "authorised" in q.lower()
                   for q in response.negotiation_questions)
    msg = response.dispute_message
    assert "confirm the agreed price" in msg
    assert "authorization" not in msg.lower()
    assert "does not appear in the agreement" not in msg
    assert "₹0.00" not in msg


def test_known_base_plan_missing_price_kind_plan_line() -> None:
    r = build_response(unpriced_plan(), None, plan_invoice(), None)
    assert r.summary.expected_payable_amount is None
    assert r.summary.potentially_disputed_amount is None
    assert not r.summary.comparable
    assert r.charge_comparison[0].status == "amount_unknown"
    assert not by_category(r, "unexpected_charge")
    assert "Fiber 100 Mbps" in r.dispute_message


def test_known_additional_charge_missing_price_withholds_expected() -> None:
    ag = agreement(agreed_charges=[BillCharge(kind="addon", label="Static IP", amount="")])
    inv = plan_invoice()
    inv.line_items.append(BillCharge(kind="addon", label="Static IP", amount="100"))
    inv.subtotal, inv.tax_amount, inv.total_payable = "899", "161.82", "1060.82"
    r = build_response(ag, None, inv, None)
    assert r.summary.expected_subtotal is None
    assert r.summary.potentially_disputed_amount is None
    assert not by_category(r, "unexpected_charge")
    assert any(row.label == "Static IP" and row.status == "amount_unknown"
               for row in r.charge_comparison)


def test_missing_description_and_price_keeps_unexpected_detection() -> None:
    ag = agreement(service_description=None, monthly_plan_charge=None, agreed_charges=[])
    r = build_response(ag, None, plan_invoice(), None)
    assert by_category(r, "unexpected_charge")
    assert r.summary.expected_payable_amount is None
    assert r.summary.potentially_disputed_amount is None


def test_missing_price_with_independent_arithmetic_error() -> None:
    inv = plan_invoice(tax_amount="200", total_payable="999")
    r = build_response(unpriced_plan(), None, inv, None)
    assert r.summary.confirmed_arithmetic_overcharge == "56.18"
    assert r.summary.potentially_disputed_amount is None
    assert by_category(r, "tax_error")
    assert "56.18" in r.dispute_message


def test_missing_price_alongside_genuine_unexpected_charge() -> None:
    r = build_response(unpriced_plan(), None, invoice(), None)
    assert len(by_category(r, "unexpected_charge")) == 2
    assert r.summary.potentially_disputed_amount is None
    assert "Entertainment add-on" in r.dispute_message
    assert "confirm the agreed price" in r.dispute_message


def test_valid_zero_priced_service_distinguished_from_unknown() -> None:
    ag = agreement(monthly_plan_charge="0", agreed_charges=[])
    inv = plan_invoice(line_items=[BillCharge(kind="plan", label="Fiber 100 Mbps", amount="0")],
                       subtotal="0", tax_amount="0", total_payable="0")
    r = build_response(ag, None, inv, None)
    assert r.summary.comparable
    assert r.summary.expected_payable_amount == r.summary.potentially_disputed_amount == "0.00"
    assert r.charge_comparison[0].status == "matched"
    assert r.dispute_message == ""
