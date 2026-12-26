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
        account_reference="ACC-1001",
        service_description="Fiber 100 Mbps",
        billing_period="2025-07",
        validity="2025-01-01 to 2025-12-31",
        monthly_plan_charge="799",
        agreed_charges=[
            BillCharge(kind="plan", label="Fiber 100 Mbps plan", amount="799",
                       source_excerpt="Monthly plan 799"),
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
        account_reference="ACC-1001",
        billing_period="2025-07-01 to 2025-07-31",
        line_items=[
            BillCharge(kind="plan", label="Fiber 100 Mbps plan", amount="799",
                       source_excerpt="Plan 799"),
            BillCharge(kind="addon", label="Entertainment add-on", amount="199",
                       source_excerpt="Entertainment 199"),
            BillCharge(kind="service", label="Additional service charge", amount="150",
                       source_excerpt="Service 150"),
        ],
        subtotal="1148",
        discount_total=None,
        tax_rate_pct="18",
        tax_amount="206.64",
        total_payable="1354.64",
    )
    base.update(overrides)
    return ExtractedInvoice(**base)


def by_category(response, category: str):  # type: ignore[no-untyped-def]
    return [f for f in response.findings if f.category == category]


def test_primary_broadband_scenario() -> None:
    response = build_response(agreement(), None, invoice(), None)
    s = response.summary
    assert s.actual_billed_amount == "1354.64"
    assert s.expected_subtotal == "799.00"
    assert s.expected_tax == "143.82"
    assert s.expected_payable_amount == "942.82"
    assert s.potentially_disputed_amount == "411.82"
    assert s.confirmed_arithmetic_overcharge == "0.00"
    assert s.comparable is True

    unexpected = by_category(response, "unexpected_charge")
    assert {f.title for f in unexpected} == {
        "Charge not in the agreement: Entertainment add-on",
        "Charge not in the agreement: Additional service charge",
    }
    assert all(f.kind == "conditional" for f in unexpected)
    # GST math on the billed subtotal is correct -> no tax_error finding.
    assert by_category(response, "tax_error") == []
    assert by_category(response, "subtotal_error") == []
    assert by_category(response, "total_error") == []
    tax_component = by_category(response, "tax_on_disputed_charges")
    assert tax_component and tax_component[0].amount == "62.82"
    # Conditional language only: never branded unauthorized or guaranteed.
    blob = (response.dispute_message + " " + " ".join(f.detail for f in response.findings)).lower()
    assert "unauthorized charge" not in blob  # absence from agreement != unauthorized
    assert "does not by itself prove" in blob  # explicit non-accusation wording
    assert "guarantee" not in blob
    assert "411.82" in response.dispute_message
    # Natural language clarification request instead of internal terminology
    assert "clarification" in response.dispute_message.lower()


def test_fully_correct_invoice() -> None:
    ag = agreement(
        monthly_plan_charge="999",
        agreed_charges=[BillCharge(kind="plan", label="Fiber 100 Mbps", amount="999")],
    )
    inv = invoice(
        line_items=[BillCharge(kind="plan", label="Fiber 100 Mbps", amount="999")],
        subtotal="999",
        tax_amount="179.82",
        total_payable="1178.82",
    )
    response = build_response(ag, None, inv, None)
    assert response.summary.potentially_disputed_amount == "0.00"
    assert response.summary.expected_payable_amount == "1178.82"
    assert response.summary.actual_billed_amount == "1178.82"
    assert by_category(response, "matches_agreement")
    assert not by_category(response, "unexpected_charge")


def test_amount_differs_from_agreement() -> None:
    inv = invoice(
        line_items=[BillCharge(kind="plan", label="Fiber 100 Mbps plan", amount="899")],
        subtotal="899",
        tax_amount="161.82",
        total_payable="1060.82",
    )
    response = build_response(agreement(), None, inv, None)
    diffs = by_category(response, "charge_difference")
    assert len(diffs) == 1 and diffs[0].amount == "100.00" and diffs[0].kind == "calculated"
    assert response.summary.potentially_disputed_amount == "118.00"


def test_duplicate_charge_counted_once() -> None:
    inv = invoice(
        line_items=[
            BillCharge(kind="plan", label="Fiber 100 Mbps plan", amount="799"),
            BillCharge(kind="addon", label="Warranty cover", amount="199"),
            BillCharge(kind="addon", label="Warranty cover", amount="199"),
        ],
        subtotal="1197",
        tax_amount="215.46",
        total_payable="1412.46",
    )
    response = build_response(agreement(), None, inv, None)
    assert len(by_category(response, "unexpected_charge")) == 1
    assert len(by_category(response, "duplicate_charge")) == 1
    # Identity check: disputed == billed - expected, never more.
    assert response.summary.potentially_disputed_amount == "469.64"
    assert Decimal(response.summary.potentially_disputed_amount) == (
        Decimal(response.summary.actual_billed_amount)
        - Decimal(response.summary.expected_payable_amount)
    )


def test_incorrect_subtotal_is_confirmed_arithmetic_error() -> None:
    inv = invoice(subtotal="1200", tax_amount="216.00", total_payable="1416.00")
    response = build_response(agreement(), None, inv, None)
    subs = by_category(response, "subtotal_error")
    assert len(subs) == 1 and subs[0].amount == "52.00" and subs[0].kind == "calculated"
    assert response.summary.confirmed_arithmetic_overcharge == "52.00"
    assert response.summary.potentially_disputed_amount == "473.18"


def test_incorrect_gst_is_confirmed_arithmetic_error() -> None:
    inv = invoice(tax_amount="300.00", total_payable="1448.00")
    response = build_response(agreement(), None, inv, None)
    taxes = by_category(response, "tax_error")
    assert len(taxes) == 1 and taxes[0].amount == "93.36"
    assert response.summary.confirmed_arithmetic_overcharge == "93.36"


def test_incorrect_total_is_confirmed_arithmetic_error() -> None:
    inv = invoice(total_payable="1400.00")
    response = build_response(agreement(), None, inv, None)
    totals = by_category(response, "total_error")
    assert len(totals) == 1 and totals[0].amount == "45.36"
    assert response.summary.confirmed_arithmetic_overcharge == "45.36"


def test_documented_discount_missing_from_invoice() -> None:
    ag = agreement(discounts=[BillCharge(kind="discount", label="Loyalty discount", amount="100")])
    inv = invoice(
        line_items=[BillCharge(kind="plan", label="Fiber 100 Mbps plan", amount="799")],
        subtotal="799",
        tax_amount="143.82",
        total_payable="942.82",
    )
    response = build_response(ag, None, inv, None)
    disc = by_category(response, "discount_missing")
    assert len(disc) == 1 and disc[0].amount == "100.00"
    assert response.summary.expected_subtotal == "699.00"
    assert response.summary.expected_payable_amount == "824.82"
    assert response.summary.potentially_disputed_amount == "118.00"


def test_discount_applied_produces_no_discount_finding() -> None:
    ag = agreement(discounts=[BillCharge(kind="discount", label="Loyalty discount", amount="100")])
    inv = invoice(
        line_items=[BillCharge(kind="plan", label="Fiber 100 Mbps plan", amount="799")],
        subtotal="799",
        discount_total="100",
        tax_amount="143.82",
        total_payable="842.82",
    )
    response = build_response(ag, None, inv, None)
    assert by_category(response, "discount_missing") == []


def test_missing_essential_values_withhold_conclusions() -> None:
    ag = agreement(monthly_plan_charge=None, agreed_charges=[], tax_rate_pct=None)
    response = build_response(ag, None, invoice(), None)
    assert response.summary.expected_payable_amount is None
    assert response.summary.potentially_disputed_amount is None
    assert response.summary.comparable is False
    assert by_category(response, "missing_information")


def test_missing_tax_rate_withholds_expected_total_only() -> None:
    ag = agreement(tax_rate_pct=None)
    inv = invoice(tax_rate_pct=None)
    response = build_response(ag, None, inv, None)
    assert response.summary.expected_subtotal == "799.00"
    assert response.summary.expected_payable_amount is None
    assert response.summary.potentially_disputed_amount is None


def test_provider_and_period_mismatch_flagged_uncertain() -> None:
    ag = agreement(provider="NetFiber Broadband", validity="2024-01-01 to 2024-12-31",
                   billing_period=None)
    inv = invoice(provider="AquaNet Services")
    response = build_response(ag, None, inv, None)
    assert by_category(response, "provider_mismatch")
    assert by_category(response, "billing_period_mismatch")
    assert all(f.kind == "uncertain" for f in response.findings
               if f.category in ("provider_mismatch", "billing_period_mismatch"))


def test_corrections_carry_user_provided_provenance() -> None:
    response = build_response(
        agreement(), None, invoice(), None, based_on_user_corrections=True
    )
    unexpected = by_category(response, "unexpected_charge")
    assert unexpected
    assert all("not independently verified" in f.detail for f in response.findings
               if f.category == "unexpected_charge")
    assert response.based_on_user_corrections is True
    # Deterministic totals unaffected by provenance labelling.
    assert response.summary.potentially_disputed_amount == "411.82"
