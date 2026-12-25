from decimal import Decimal

from backend.app.offers import Charge, ExtractedOffer, build_response, calculate_offer


def offer_a(**overrides: object) -> ExtractedOffer:
    base: dict = dict(
        description="Smartphone Pixel 8 128GB",
        provider="Store A",
        cash_price="33000",
        monthly_emi="2500",
        installments=12,
        charges=[
            Charge(kind="processing", label="Processing fee", amount="999",
                   mandatory="mandatory", included_in_emi=False),
            Charge(kind="addon", label="Extended warranty", amount="1499",
                   mandatory="unknown", included_in_emi=False),
        ],
    )
    base.update(overrides)
    return ExtractedOffer(**base)


def offer_b(**overrides: object) -> ExtractedOffer:
    base: dict = dict(
        description="Smartphone Pixel 8 128GB",
        provider="Store B",
        cash_price="32500",
        monthly_emi="2400",
        installments=12,
        charges=[
            Charge(kind="processing", label="Processing fee", amount="499",
                   mandatory="mandatory", included_in_emi=False),
            Charge(kind="addon", label="Premium case bundle", amount="2000",
                   mandatory="unknown", included_in_emi=False),
        ],
    )
    base.update(overrides)
    return ExtractedOffer(**base)


def test_mandated_scenario_totals_and_difference() -> None:
    response = build_response(offer_a(), None, offer_b(), None, None)
    # A: 2500*12 + 999 + 1499 = 32498 ; B: 2400*12 + 499 + 2000 = 31299
    assert response.offer_a.calculation.total_payable == "32498.00"
    assert response.offer_b.calculation.total_payable == "31299.00"
    assert response.offer_a.calculation.total_installments == "30000.00"
    assert response.offer_a.calculation.processing_fees == "999.00"
    assert response.offer_a.calculation.additional_charges == "1499.00"
    assert response.comparison.total_difference == "1199.00"
    assert response.comparison.potential_savings == "1199.00"
    assert response.comparison.cheaper_offer == "B"
    assert response.comparison.comparable is True
    kinds = {f.kind for f in response.findings}
    assert {"verified", "calculated"} <= kinds
    assert any("3199" not in q and "Extended warranty" in q and "mandatory" in q
               for q in response.negotiation_questions)
    assert "31299.00" in response.negotiation_script


def test_conditional_scenario_optional_addon_removed() -> None:
    a = offer_a()
    a.charges[1].mandatory = "optional"  # user/evidence confirms optional
    response = build_response(a, None, offer_b(), None, None)
    assert len(response.conditional_savings) == 1
    saving = response.conditional_savings[0]
    assert saving.offer == "A"
    assert saving.amount == "1499.00"
    assert saving.revised_total == "30999.00"  # 32498 - 1499
    assert saving.savings_vs_other_offer == "300.00"  # positive saving vs B 31299 (OI-002)
    assert saving.additional_cost_vs_other_offer == "0.00"
    assert "Conditional" in saving.note
    assert any(f.kind == "conditional" for f in response.findings)


def test_unknown_mandatory_is_never_treated_as_conditional_saving() -> None:
    response = build_response(offer_a(), None, offer_b(), None, None)
    assert response.conditional_savings == []


def test_charges_included_in_emi_are_not_double_counted() -> None:
    a = offer_a()
    a.charges[0].included_in_emi = True  # processing fee already inside EMI
    calc = calculate_offer(a)
    assert calc.processing_fees == "0.00"
    assert calc.total_payable == "31499.00"  # 30000 + 1499 only


def test_down_payment_and_cash_reference() -> None:
    a = offer_a(down_payment="5000")
    calc = calculate_offer(a)
    assert calc.total_payable == "37498.00"
    assert calc.additional_cost_vs_cash == "4498.00"  # vs cash_price 33000
    calc_ref = calculate_offer(a, reference_cash_price="34000")
    assert calc_ref.additional_cost_vs_cash == "3498.00"


def test_missing_emi_blocks_authoritative_total() -> None:
    calc = calculate_offer(offer_a(monthly_emi=None))
    assert calc.total_payable is None
    assert calc.complete is False
    assert "monthly_emi" in calc.missing_fields

    response = build_response(offer_a(monthly_emi=None), None, offer_b(), None, None)
    assert response.comparison.comparable is False
    assert response.comparison.cheaper_offer is None
    assert any(f.kind == "uncertain" for f in response.findings)


def test_unknown_charge_inclusion_blocks_total_with_warning() -> None:
    a = offer_a()
    a.charges[1].included_in_emi = None
    calc = calculate_offer(a)
    assert calc.total_payable is None
    assert "charge_emi_inclusion" in calc.missing_fields
    assert any("unclear" in w for w in calc.warnings)


def test_malformed_charge_amount_is_flagged_not_guessed() -> None:
    a = offer_a()
    a.charges[1].amount = "not-a-number"
    calc = calculate_offer(a)
    assert calc.total_payable is None
    assert any("could not be interpreted" in w for w in calc.warnings)


def test_non_comparable_descriptions_warn() -> None:
    a = offer_a(description="Smartphone Pixel 8 128GB")
    b = offer_b(description="Refrigerator double door 300L")
    response = build_response(a, None, b, None, None)
    assert response.comparison.comparable is False
    assert any("like-for-like" in w for w in response.comparison.warnings)
    # Totals still shown, but not presented as comparable.
    assert response.offer_a.calculation.total_payable == "32498.00"


def test_interest_rate_never_inferred() -> None:
    calc = calculate_offer(offer_a())
    assert any("interest rate" in w.lower() for w in calc.warnings)
    assert Decimal("32498.00") == Decimal(calc.total_payable or "0")
