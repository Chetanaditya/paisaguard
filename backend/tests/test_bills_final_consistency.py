"""Final consistency regressions: BI-017 (cross-provider comparisons) and
BI-018 (conflicting base-plan comparison rows). Deterministic tests only.
"""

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
        validity="2025-01-01 to 2025-12-31",
        monthly_plan_charge="799.00",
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
        line_items=[BillCharge(kind="plan", label="Monthly broadband plan", amount="999.00")],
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


# ---------------- BI-017 ----------------


def test_bi017_exact_cross_provider_reproduction() -> None:
    response = build_response(agreement(), None, invoice(provider="SkyLink Broadband"), None)
    s = response.summary
    assert response.charge_comparison == []
    assert s.comparable is False
    assert s.potentially_disputed_amount is None
    assert s.conditional_disputed_gst is None
    # Agreement-derived totals are not presented as expected amounts.
    assert s.expected_subtotal is None
    assert s.expected_tax is None
    assert s.expected_payable_amount is None
    # Invoice-side figures preserved independently.
    assert s.actual_billed_amount == "1178.82"
    assert s.billed_subtotal == "999.00"
    assert s.billed_tax == "179.82"
    assert s.correct_tax_on_billed_subtotal == "179.82"
    assert by_category(response, "provider_mismatch")
    assert "correct provider" in response.dispute_message.lower()


def test_bi017_missing_provider_identity_suppresses_comparison() -> None:
    response = build_response(agreement(provider=None), None, invoice(), None)
    assert response.charge_comparison == []
    assert response.summary.comparable is False
    assert response.summary.expected_payable_amount is None
    assert by_category(response, "provider_mismatch")


def test_bi017_ambiguous_generic_only_provider_suppresses_comparison() -> None:
    response = build_response(
        agreement(provider="Broadband Services"), None, invoice(), None
    )
    assert response.charge_comparison == []
    assert response.summary.comparable is False
    assert by_category(response, "provider_mismatch")


def test_bi017_mismatch_with_arithmetic_error_preserved() -> None:
    inv = invoice(
        provider="SkyLink Broadband",
        subtotal="1050.00",
        tax_amount="189.00",
        total_payable="1239.00",
    )
    response = build_response(agreement(), None, inv, None)
    assert response.charge_comparison == []
    assert by_category(response, "subtotal_error")
    assert response.summary.confirmed_arithmetic_overcharge == "51.00"
    assert response.summary.potentially_disputed_amount is None


# ---------------- BI-018 ----------------


def conflict_agreement(**overrides: object) -> ExtractedAgreement:
    base: dict = dict(
        monthly_plan_charge="799.00",
        agreed_charges=[
            BillCharge(kind="plan", label="Monthly broadband plan", amount="899.00")
        ],
    )
    base.update(overrides)
    return agreement(**base)


def test_bi018_exact_conflicting_price_reproduction() -> None:
    response = build_response(conflict_agreement(), None, invoice(), None)
    s = response.summary
    assert s.comparable is False
    assert s.expected_subtotal is None
    assert s.expected_tax is None
    assert s.expected_payable_amount is None
    assert s.potentially_disputed_amount is None
    row = response.charge_comparison[0]
    assert row.status == "amount_conflict"
    assert row.agreed_amount is None
    assert row.difference is None
    assert row.invoiced_amount == "999.00"
    conflicts = by_category(response, "amount_conflict")
    assert len(conflicts) == 1
    assert "799" in conflicts[0].detail and "899" in conflicts[0].detail


def test_bi018_conflict_with_legitimate_addon_preserved() -> None:
    ag = conflict_agreement(
        agreed_charges=[
            BillCharge(kind="plan", label="Monthly broadband plan", amount="899.00"),
            BillCharge(kind="addon", label="Static IP", amount="100.00"),
        ]
    )
    inv = invoice(
        line_items=[
            BillCharge(kind="plan", label="Monthly broadband plan", amount="999.00"),
            BillCharge(kind="addon", label="Static IP", amount="100.00"),
        ],
        subtotal="1099.00",
        tax_amount="197.82",
        total_payable="1296.82",
    )
    response = build_response(ag, None, inv, None)
    rows = {row.label: row for row in response.charge_comparison}
    assert rows["Monthly broadband plan"].status == "amount_conflict"
    assert rows["Monthly broadband plan"].agreed_amount is None
    assert rows["Static IP"].status == "matched"
    assert rows["Static IP"].agreed_amount == "100.00"
    assert response.summary.expected_payable_amount is None


def test_bi018_conflict_resolved_through_corrected_inputs() -> None:
    ag = conflict_agreement(monthly_plan_charge="899.00")
    response = build_response(
        ag, None, invoice(), None, based_on_user_corrections=True
    )
    assert by_category(response, "amount_conflict") == []
    row = response.charge_comparison[0]
    assert row.status == "amount_differs"
    assert row.agreed_amount == "899.00"
    assert row.difference == "100.00"
    assert response.summary.expected_payable_amount == "1060.82"
    assert response.summary.potentially_disputed_amount == "118.00"


def test_missing_price_and_semantic_matching_preserved() -> None:
    # BI-013: recognised service, unknown price.
    ag_missing = agreement(monthly_plan_charge=None, agreed_charges=[])
    inv_missing = invoice(
        line_items=[BillCharge(kind="other", label="Monthly broadband plan", amount="799.00", quantity="1")],
        subtotal="799.00",
        tax_amount="143.82",
        total_payable="942.82",
    )
    r1 = build_response(ag_missing, None, inv_missing, None)
    assert r1.charge_comparison[0].status == "amount_unknown"
    assert r1.summary.expected_payable_amount is None

    # BI-015: synonym-equivalent renamed service matches.
    inv_renamed = invoice(
        line_items=[BillCharge(kind="plan", label="Monthly internet subscription", amount="799.00")],
        subtotal="799.00",
        tax_amount="143.82",
        total_payable="942.82",
    )
    r2 = build_response(agreement(), None, inv_renamed, None)
    assert r2.charge_comparison[0].status == "matched"
    assert r2.summary.potentially_disputed_amount == "0.00"
    assert r2.dispute_message == ""
