"""Regression tests for BI-010: canonical agreement charges for matching
and expected-subtotal calculation. Deterministic engine tests only."""

from decimal import Decimal

from backend.app.bills import (
    BillCharge,
    ExtractedAgreement,
    ExtractedInvoice,
    _canonical_agreed_charges,
    build_response,
)


def agreement(**overrides: object) -> ExtractedAgreement:
    base: dict = dict(
        provider="NetFiber Broadband",
        customer="S. Mehta",
        account_reference="NB-8842",
        service_description="Monthly broadband plan",
        billing_period="2025-07-01 to 2025-07-31",
        validity="2025-01-01 to 2025-12-31",
        monthly_plan_charge="799.00",
        agreed_charges=[
            BillCharge(kind="addon", label="Entertainment add-on", amount="199.00", quantity="1"),
        ],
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
            BillCharge(kind="plan", label="Monthly broadband plan", amount="799.00"),
            BillCharge(kind="addon", label="Entertainment add-on", amount="199.00", quantity="1"),
            BillCharge(kind="addon", label="Entertainment add-on", amount="199.00", quantity="1"),
        ],
        subtotal="1197.00",
        discount_total="0.00",
        tax_rate_pct="18",
        tax_amount="215.46",
        total_payable="1412.46",
    )
    base.update(overrides)
    return ExtractedInvoice(**base)


def by_category(response, category: str):  # type: ignore[no-untyped-def]
    return [f for f in response.findings if f.category == category]


def test_exact_bi_mt_004_reproduction() -> None:
    response = build_response(agreement(), None, invoice(), None)
    s = response.summary
    assert s.expected_subtotal == "998.00"
    assert s.expected_tax == "179.64"
    assert s.expected_payable_amount == "1177.64"
    assert s.conditional_disputed_gst == "35.82"
    assert s.potentially_disputed_amount == "234.82"
    assert s.confirmed_arithmetic_overcharge == "0.00"
    assert s.actual_billed_amount == "1412.46"
    assert len(by_category(response, "duplicate_charge")) == 1
    # Consistency: matched comparison rows sum to the expected subtotal.
    matched_sum = sum(
        Decimal(row.agreed_amount)
        for row in response.charge_comparison
        if row.agreed_amount is not None and row.status in ("matched", "amount_differs")
    )
    assert matched_sum == Decimal(s.expected_subtotal)


def test_base_plan_plus_legitimate_addon_no_duplicate() -> None:
    inv = invoice(
        line_items=[
            BillCharge(kind="plan", label="Monthly broadband plan", amount="799.00"),
            BillCharge(kind="addon", label="Entertainment add-on", amount="199.00"),
        ],
        subtotal="998.00",
        tax_amount="179.64",
        total_payable="1177.64",
    )
    response = build_response(agreement(), None, inv, None)
    assert response.summary.expected_subtotal == "998.00"
    assert response.summary.potentially_disputed_amount == "0.00"
    assert by_category(response, "duplicate_charge") == []
    assert by_category(response, "unexpected_charge") == []
    assert response.dispute_message == ""


def test_base_plan_plus_multiple_legitimate_addons() -> None:
    ag = agreement(
        agreed_charges=[
            BillCharge(kind="addon", label="Entertainment add-on", amount="199.00"),
            BillCharge(kind="addon", label="Static IP", amount="149.00"),
        ]
    )
    inv = invoice(
        line_items=[
            BillCharge(kind="plan", label="Monthly broadband plan", amount="799.00"),
            BillCharge(kind="addon", label="Entertainment add-on", amount="199.00"),
            BillCharge(kind="service", label="Static IP", amount="149.00"),
        ],
        subtotal="1147.00",
        tax_amount="206.46",
        total_payable="1353.46",
    )
    response = build_response(ag, None, inv, None)
    assert response.summary.expected_subtotal == "1147.00"
    assert response.summary.potentially_disputed_amount == "0.00"
    assert response.dispute_message == ""


def test_base_plan_already_in_agreed_charges_with_addons_not_double_counted() -> None:
    ag = agreement(
        agreed_charges=[
            BillCharge(kind="plan", label="Monthly broadband plan", amount="799.00"),
            BillCharge(kind="addon", label="Entertainment add-on", amount="199.00"),
        ]
    )
    canonical = _canonical_agreed_charges(ag)
    assert [c.label for c in canonical] == ["Monthly broadband plan", "Entertainment add-on"]
    response = build_response(ag, None, invoice(), None)
    assert response.summary.expected_subtotal == "998.00"
    assert response.summary.potentially_disputed_amount == "234.82"


def test_equal_amount_unrelated_addon_not_deduplicated() -> None:
    ag = agreement(
        monthly_plan_charge="999.00",
        agreed_charges=[BillCharge(kind="addon", label="Setup fee", amount="999.00")],
    )
    inv = invoice(
        line_items=[
            BillCharge(kind="other", label="Monthly broadband plan", amount="999.00"),
            BillCharge(kind="addon", label="Setup fee", amount="999.00"),
        ],
        subtotal="1998.00",
        tax_amount="359.64",
        total_payable="2357.64",
    )
    response = build_response(ag, None, inv, None)
    assert response.summary.expected_subtotal == "1998.00"
    assert response.summary.potentially_disputed_amount == "0.00"
    assert by_category(response, "unexpected_charge") == []


def test_discounts_with_additional_charges() -> None:
    ag = agreement(
        discounts=[BillCharge(kind="discount", label="Loyalty discount", amount="100.00")]
    )
    inv = invoice(
        line_items=[
            BillCharge(kind="plan", label="Monthly broadband plan", amount="799.00"),
            BillCharge(kind="addon", label="Entertainment add-on", amount="199.00"),
        ],
        subtotal="998.00",
        tax_amount="161.64",  # 18% of (998 - 100 discounted base 898)
        total_payable="1159.64",
    )
    response = build_response(ag, None, inv, None)
    assert response.summary.expected_subtotal == "898.00"
    assert response.summary.expected_tax == "161.64"
    assert response.summary.expected_payable_amount == "1059.64"
    # Invoice did not apply the documented discount (only via tax base here);
    # discount finding is present and expected math nets it out.
    assert by_category(response, "discount_missing")


def test_only_monthly_base_plan() -> None:
    ag = agreement(agreed_charges=[])
    inv = invoice(
        line_items=[BillCharge(kind="other", label="Monthly broadband plan", amount="799.00", quantity="1")],
        subtotal="799.00",
        tax_amount="143.82",
        total_payable="942.82",
    )
    response = build_response(ag, None, inv, None)
    assert response.summary.expected_subtotal == "799.00"
    assert response.summary.potentially_disputed_amount == "0.00"
    assert response.dispute_message == ""


def test_missing_and_conflicting_base_plan_information() -> None:
    # Missing entirely: no monthly charge and no agreed charges -> withheld.
    ag_missing = agreement(monthly_plan_charge=None, agreed_charges=[])
    response = build_response(ag_missing, None, invoice(), None)
    assert response.summary.expected_subtotal is None
    assert response.summary.expected_payable_amount is None
    assert response.summary.potentially_disputed_amount is None

    # Conflicting: agreed plan charge (899) differs from monthly_plan_charge (799).
    # Canonical list still contains the agreed charge once (no double count),
    # but BI-012 now withholds expected totals until the conflict is resolved
    # instead of silently selecting the agreed amount. (Supersedes the
    # BI-010-era expectation; covered fully in test_bills_consolidated.)
    ag_conflict = agreement(
        agreed_charges=[
            BillCharge(kind="plan", label="Monthly broadband plan", amount="899.00"),
            BillCharge(kind="addon", label="Entertainment add-on", amount="199.00"),
        ]
    )
    canonical = _canonical_agreed_charges(ag_conflict)
    assert [c.amount for c in canonical] == ["899.00", "199.00"]
    inv = invoice(
        line_items=[
            BillCharge(kind="plan", label="Monthly broadband plan", amount="899.00"),
            BillCharge(kind="addon", label="Entertainment add-on", amount="199.00"),
        ],
        subtotal="1098.00",
        tax_amount="197.64",
        total_payable="1295.64",
    )
    response2 = build_response(ag_conflict, None, inv, None)
    assert response2.summary.expected_subtotal is None
    assert response2.summary.potentially_disputed_amount is None
    assert [f for f in response2.findings if f.category == "amount_conflict"]
