"""Regression tests for manual-review defects BI-005, BI-006, BI-007.

Pure deterministic engine tests (build_response) — no Sarvam calls.
"""

from decimal import Decimal

from backend.app.bills import (
    BillCharge,
    ExtractedAgreement,
    ExtractedInvoice,
    build_response,
)


def agreement(**overrides: object) -> ExtractedAgreement:
    base: dict = dict(
        provider="NetFiber Broadband",
        customer="S. Mehta",
        account_reference="NB-8842",
        service_description="Monthly broadband plan",
        billing_period="2025-07-01 to 2025-07-31",
        validity="2025-07-01 to 2025-07-31",
        monthly_plan_charge="999.00",
        agreed_charges=[],
        discounts=[],
        tax_rate_pct="18",
    )
    base.update(overrides)
    return ExtractedAgreement(**base)


def invoice(**overrides: object) -> ExtractedInvoice:
    base: dict = dict(
        provider="NetFiber Broadband",
        customer="S. Mehta",
        account_reference="NB-8842",
        billing_period="2025-07-01 to 2025-07-31",
        line_items=[
            BillCharge(kind="other", label="Monthly broadband plan", amount="999.00", quantity="1"),
        ],
        subtotal="999.00",
        discount_total="0.00",
        tax_rate_pct="18",
        tax_amount="179.82",
        total_payable="1178.82",
    )
    base.update(overrides)
    return ExtractedInvoice(**base)


def by_category(response, category: str):  # type: ignore[no-untyped-def]
    return [f for f in response.findings if f.category == category]


def test_exact_manual_reproduction_correct_invoice() -> None:
    """BI-005/006/007 exact reproduction from BI-MT-001."""
    response = build_response(agreement(), None, invoice(), None)
    s = response.summary
    assert s.expected_payable_amount == "1178.82"
    assert s.actual_billed_amount == "1178.82"
    assert s.potentially_disputed_amount == "0.00"
    assert s.confirmed_arithmetic_overcharge == "0.00"
    # Base plan recognised (kind "other" must not matter), no false positives.
    assert by_category(response, "unexpected_charge") == []
    assert by_category(response, "tax_on_disputed_charges") == []
    assert by_category(response, "charge_difference") == []
    matched = by_category(response, "matches_agreement")
    assert len(matched) == 1 and matched[0].kind == "verified"
    # No dispute machinery for a correct invoice.
    assert response.negotiation_questions == []
    assert response.dispute_message == ""
    assert len(response.charge_comparison) == 1
    row = response.charge_comparison[0]
    assert row.status == "matched" and row.invoiced_amount == "999.00"


def test_base_plan_only_monthly_plan_charge_kind_plan() -> None:
    ag = agreement(service_description="Fiber 100 Mbps", agreed_charges=[])
    inv = invoice(
        line_items=[BillCharge(kind="plan", label="Fiber 100 Mbps plan", amount="999.00")],
    )
    response = build_response(ag, None, inv, None)
    assert by_category(response, "unexpected_charge") == []
    assert response.summary.potentially_disputed_amount == "0.00"
    assert response.dispute_message == ""


def test_base_plan_also_in_agreed_charges_not_double_counted() -> None:
    ag = agreement(
        agreed_charges=[
            BillCharge(kind="plan", label="Monthly broadband plan", amount="999.00")
        ]
    )
    response = build_response(ag, None, invoice(), None)
    assert len(response.charge_comparison) == 1
    assert response.summary.expected_subtotal == "999.00"  # not 1998
    assert response.summary.expected_payable_amount == "1178.82"
    assert response.summary.potentially_disputed_amount == "0.00"
    assert response.dispute_message == ""


def test_base_plan_equivalent_description_word_order() -> None:
    ag = agreement(service_description="Broadband monthly plan", agreed_charges=[])
    response = build_response(ag, None, invoice(), None)
    assert by_category(response, "unexpected_charge") == []
    assert response.charge_comparison[0].status == "matched"


def test_unrelated_charge_same_amount_not_matched_to_base_plan() -> None:
    # Plan line matches; an unrelated 999 charge must stay unexpected (BI-005 req 4).
    inv = invoice(
        line_items=[
            BillCharge(kind="other", label="Monthly broadband plan", amount="999.00", quantity="1"),
            BillCharge(kind="other", label="Installation fee", amount="999.00"),
        ],
        subtotal="1998.00",
        tax_amount="359.64",
        total_payable="2357.64",
    )
    response = build_response(agreement(), None, inv, None)
    unexpected = by_category(response, "unexpected_charge")
    assert [f.title for f in unexpected] == ["Charge not in the agreement: Installation fee"]
    assert response.summary.potentially_disputed_amount == "1178.82"

    # Only an unrelated 999 charge present: base plan must be missing, not matched.
    inv_only_other = invoice(
        line_items=[BillCharge(kind="other", label="Installation fee", amount="999.00")],
    )
    response2 = build_response(agreement(), None, inv_only_other, None)
    statuses = {row.label: row.status for row in response2.charge_comparison}
    assert statuses["Monthly broadband plan"] == "missing_from_invoice"
    assert statuses["Installation fee"] == "unexpected"


def test_zero_net_with_offsetting_discrepancies_not_suppressed() -> None:
    ag = agreement(
        monthly_plan_charge="799",
        service_description="Fiber 100 Mbps",
        agreed_charges=[
            BillCharge(kind="plan", label="Fiber 100 Mbps plan", amount="799"),
            BillCharge(kind="addon", label="Static IP", amount="100"),
        ],
    )
    inv = invoice(
        line_items=[BillCharge(kind="plan", label="Fiber 100 Mbps plan", amount="899")],
        subtotal="899",
        discount_total=None,
        tax_amount="161.82",
        total_payable="1060.82",
    )
    response = build_response(ag, None, inv, None)
    assert response.summary.potentially_disputed_amount == "0.00"
    assert response.summary.expected_payable_amount == "1060.82"
    # Individual discrepancies survive the zero net gap.
    assert by_category(response, "charge_difference")
    assert by_category(response, "missing_charge")
    assert by_category(response, "matches_agreement") == []
    assert by_category(response, "tax_on_disputed_charges") == []
    assert response.dispute_message != ""
    # Charge labels preserved in dispute message


def test_existing_411_82_scenario_unchanged() -> None:
    ag = agreement(
        monthly_plan_charge="799",
        service_description="Fiber 100 Mbps",
        agreed_charges=[BillCharge(kind="plan", label="Fiber 100 Mbps", amount="799")],
    )
    inv = invoice(
        line_items=[
            BillCharge(kind="plan", label="Fiber 100 Mbps", amount="799"),
            BillCharge(kind="addon", label="Entertainment add-on", amount="199"),
            BillCharge(kind="service", label="Additional service charge", amount="150"),
        ],
        subtotal="1148",
        discount_total=None,
        tax_amount="206.64",
        total_payable="1354.64",
    )
    response = build_response(ag, None, inv, None)
    assert response.summary.potentially_disputed_amount == "411.82"
    assert response.summary.confirmed_arithmetic_overcharge == "0.00"
    tax_findings = by_category(response, "tax_on_disputed_charges")
    assert len(tax_findings) == 1 and tax_findings[0].amount == "62.82"
    assert Decimal(response.summary.potentially_disputed_amount) == Decimal("411.82")
