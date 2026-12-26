"""Consolidated regression tests: BI-011, BI-012, BI-014, BI-015, BI-016.

Deterministic engine tests only — no Sarvam calls.
"""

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
        line_items=[BillCharge(kind="plan", label="Monthly broadband plan", amount="799.00")],
        subtotal="799.00",
        discount_total="0.00",
        tax_rate_pct="18",
        tax_amount="143.82",
        total_payable="942.82",
    )
    base.update(overrides)
    return ExtractedInvoice(**base)


def by_category(response, category: str):  # type: ignore[no-untyped-def]
    return [f for f in response.findings if f.category == category]


# ---------------- BI-011 / BI-012 ----------------


def test_bi011_base_plan_twice_equivalent_descriptions_not_double_counted() -> None:
    ag = agreement(
        agreed_charges=[
            BillCharge(kind="other", label="Monthly internet subscription", amount="799.00"),
            BillCharge(kind="addon", label="Static IP", amount="100.00"),
        ]
    )
    canonical = _canonical_agreed_charges(ag)
    assert [c.label for c in canonical] == ["Monthly internet subscription", "Static IP"]
    inv = invoice(
        line_items=[
            BillCharge(kind="plan", label="Monthly broadband plan", amount="799.00"),
            BillCharge(kind="addon", label="Static IP", amount="100.00"),
        ],
        subtotal="899.00",
        tax_amount="161.82",
        total_payable="1060.82",
    )
    response = build_response(ag, None, inv, None)
    assert response.summary.expected_subtotal == "899.00"
    assert response.summary.potentially_disputed_amount == "0.00"
    assert by_category(response, "unexpected_charge") == []


def test_bi011_ambiguous_identity_withholds_expected() -> None:
    ag = agreement(
        service_description="Broadband service",
        agreed_charges=[BillCharge(kind="other", label="Home internet", amount="799.00")],
    )
    response = build_response(ag, None, invoice(), None)
    assert response.summary.expected_subtotal is None
    assert response.summary.potentially_disputed_amount is None
    ambiguous = by_category(response, "amount_conflict")
    assert ambiguous and ambiguous[0].kind == "uncertain"
    assert ambiguous[0].title == "Base plan identity is ambiguous"


def test_bi012_conflicting_amounts_withheld_then_resolved_by_correction() -> None:
    ag = agreement(
        agreed_charges=[BillCharge(kind="plan", label="Monthly broadband plan", amount="899.00")]
    )
    inv = invoice(
        line_items=[BillCharge(kind="plan", label="Monthly broadband plan", amount="899.00")],
        subtotal="899.00",
        tax_amount="161.82",
        total_payable="1060.82",
    )
    response = build_response(ag, None, inv, None)
    conflicts = by_category(response, "amount_conflict")
    assert len(conflicts) == 1 and conflicts[0].kind == "uncertain"
    assert "799" in conflicts[0].detail and "899" in conflicts[0].detail
    assert response.summary.expected_subtotal is None
    assert response.summary.potentially_disputed_amount is None
    assert any("confirm the correct agreed monthly plan amount" in q
               for q in response.negotiation_questions)

    # Resolution through corrected inputs: monthly aligned to agreed charge.
    corrected = agreement(
        monthly_plan_charge="899.00",
        agreed_charges=[BillCharge(kind="plan", label="Monthly broadband plan", amount="899.00")],
    )
    resolved = build_response(corrected, None, inv, None, based_on_user_corrections=True)
    assert by_category(resolved, "amount_conflict") == []
    assert resolved.summary.expected_subtotal == "899.00"
    assert resolved.summary.potentially_disputed_amount == "0.00"


def test_bi012_conflict_preserves_invoice_arithmetic_validation() -> None:
    ag = agreement(
        agreed_charges=[BillCharge(kind="plan", label="Monthly broadband plan", amount="899.00")]
    )
    inv = invoice(
        line_items=[BillCharge(kind="plan", label="Monthly broadband plan", amount="899.00")],
        subtotal="950.00",  # wrong: lines sum to 899
        tax_amount="171.00",
        total_payable="1121.00",
    )
    response = build_response(ag, None, inv, None)
    assert by_category(response, "subtotal_error")
    assert response.summary.confirmed_arithmetic_overcharge == "51.00"
    assert response.summary.expected_payable_amount is None


# ---------------- BI-014 ----------------


def test_bi014_exact_cross_provider_reproduction() -> None:
    ag = agreement()
    inv = invoice(
        provider="SkyLink Broadband",
        line_items=[BillCharge(kind="plan", label="Monthly broadband plan", amount="999.00")],
        subtotal="999.00",
        tax_amount="179.82",
        total_payable="1178.82",
    )
    response = build_response(ag, None, inv, None)
    s = response.summary
    assert s.comparable is False
    assert s.potentially_disputed_amount is None
    assert s.conditional_disputed_gst is None
    assert by_category(response, "provider_mismatch")
    assert by_category(response, "charge_difference") == []
    assert "236" not in response.dispute_message
    assert "provider identity" in response.dispute_message.lower()
    assert "correct provider" in response.dispute_message.lower()


def test_bi014_generic_words_do_not_establish_identity() -> None:
    inv = invoice(provider="AquaNet Broadband")
    response = build_response(agreement(), None, inv, None)
    assert response.summary.comparable is False
    assert by_category(response, "provider_mismatch")


def test_bi014_harmless_name_variations_match() -> None:
    for variant in ("NETFIBER BROADBAND PVT. LTD.", "Net-Fiber Broadband", "netfiber broadband"):
        inv = invoice(provider=variant)
        response = build_response(agreement(), None, inv, None)
        assert response.summary.comparable is True, variant
        assert by_category(response, "provider_mismatch") == [], variant


def test_bi014_missing_provider_identity_not_comparable() -> None:
    response = build_response(agreement(provider=None), None, invoice(), None)
    assert response.summary.comparable is False
    assert response.summary.potentially_disputed_amount is None
    assert by_category(response, "provider_mismatch")


def test_bi014_mismatch_plus_invoice_arithmetic_error_preserved() -> None:
    inv = invoice(
        provider="SkyLink Broadband",
        line_items=[BillCharge(kind="plan", label="Monthly broadband plan", amount="999.00")],
        subtotal="1050.00",
        tax_amount="189.00",
        total_payable="1239.00",
    )
    response = build_response(agreement(), None, inv, None)
    assert by_category(response, "subtotal_error")
    assert response.summary.confirmed_arithmetic_overcharge == "51.00"
    assert response.summary.potentially_disputed_amount is None
    assert response.summary.comparable is False


# ---------------- BI-015 ----------------


def test_bi015_exact_renamed_service_reproduction() -> None:
    inv = invoice(
        line_items=[BillCharge(kind="plan", label="Monthly internet subscription", amount="799.00")],
    )
    response = build_response(agreement(), None, inv, None)
    assert response.summary.potentially_disputed_amount == "0.00"
    assert by_category(response, "unexpected_charge") == []
    assert by_category(response, "missing_charge") == []
    assert response.charge_comparison[0].status == "matched"
    assert response.dispute_message == ""


def test_bi015_equivalent_description_different_amount_still_differs() -> None:
    inv = invoice(
        line_items=[BillCharge(kind="plan", label="Monthly internet subscription", amount="899.00")],
        subtotal="899.00",
        tax_amount="161.82",
        total_payable="1060.82",
    )
    response = build_response(agreement(), None, inv, None)
    diffs = by_category(response, "charge_difference")
    assert len(diffs) == 1 and diffs[0].amount == "100.00"
    assert response.summary.potentially_disputed_amount == "118.00"


def test_bi015_unrelated_same_amount_not_matched_by_price() -> None:
    inv = invoice(
        line_items=[
            BillCharge(kind="plan", label="Monthly internet subscription", amount="799.00"),
            BillCharge(kind="other", label="Installation fee", amount="799.00"),
        ],
        subtotal="1598.00",
        tax_amount="287.64",
        total_payable="1885.64",
    )
    response = build_response(agreement(), None, inv, None)
    unexpected = by_category(response, "unexpected_charge")
    assert [f.title for f in unexpected] == ["Charge not in the agreement: Installation fee"]


def test_bi015_ambiguous_identity_uses_uncertain_status() -> None:
    ag = agreement(service_description="Fiber 100 Mbps plan", agreed_charges=[])
    inv = invoice(
        line_items=[BillCharge(kind="plan", label="Home internet package", amount="799.00")],
    )
    response = build_response(ag, None, inv, None)
    assert response.charge_comparison[0].status == "identity_uncertain"
    uncertain = by_category(response, "service_identity_uncertain")
    assert len(uncertain) == 1 and uncertain[0].kind == "uncertain"
    assert by_category(response, "unexpected_charge") == []
    assert by_category(response, "missing_charge") == []
    assert any("same service" in q for q in response.negotiation_questions)


def test_bi015_genuine_unexpected_and_duplicate_preserved() -> None:
    inv = invoice(
        line_items=[
            BillCharge(kind="plan", label="Monthly broadband plan", amount="799.00"),
            BillCharge(kind="addon", label="Warranty cover", amount="199.00"),
            BillCharge(kind="addon", label="Warranty cover", amount="199.00"),
        ],
        subtotal="1197.00",
        tax_amount="215.46",
        total_payable="1412.46",
    )
    response = build_response(agreement(), None, inv, None)
    assert len(by_category(response, "unexpected_charge")) == 1
    assert len(by_category(response, "duplicate_charge")) == 1
    assert response.summary.potentially_disputed_amount == "469.64"


# ---------------- BI-016 ----------------


def test_bi016_exact_correction_provenance_reproduction() -> None:
    evidence = {"documents": [{"text": "Monthly broadband plan: INR 799.00. GST: 18%."}]}
    ag = agreement(monthly_plan_charge="899.00")  # user-corrected value
    inv = invoice(
        line_items=[BillCharge(kind="plan", label="Monthly broadband plan", amount="999.00")],
        subtotal="999.00",
        tax_amount="179.82",
        total_payable="1178.82",
    )
    response = build_response(
        ag, evidence, inv, None, based_on_user_corrections=True
    )
    assert response.based_on_user_corrections is True
    assert response.summary.expected_payable_amount == "1060.82"
    assert response.summary.potentially_disputed_amount == "118.00"
    # Original evidence preserved unchanged.
    assert response.agreement_evidence == evidence
    # Wording acknowledges user-provided input; never claims agreement states it.
    blob = " ".join(f.detail for f in response.findings) + " " + response.dispute_message
    assert "corrected by you" in blob
    assert "agreement states 899" not in blob
    assert "agreement states 899.00" not in blob
    assert any("corrected agreed amount you provided" in q
               for q in response.negotiation_questions)
    assert not any("when the agreement states 899" in q
                   for q in response.negotiation_questions)


def test_bi016_document_path_wording_unchanged() -> None:
    ag = agreement(monthly_plan_charge="899.00")
    inv = invoice(
        line_items=[BillCharge(kind="plan", label="Monthly broadband plan", amount="999.00")],
        subtotal="999.00",
        tax_amount="179.82",
        total_payable="1178.82",
    )
    response = build_response(ag, None, inv, None, based_on_user_corrections=False)
    assert any("when the agreement states 899.00" in q
               for q in response.negotiation_questions)


def test_bi_mt_009_financial_decomposition_preserved() -> None:
    inv = invoice(
        line_items=[
            BillCharge(kind="plan", label="Monthly broadband plan", amount="799.00"),
            BillCharge(kind="addon", label="Entertainment add-on", amount="199.00"),
            BillCharge(kind="service", label="Additional service charge", amount="150.00"),
        ],
        subtotal="1148.00",
        tax_amount="302.00",  # correct-on-billed 206.64 -> arithmetic error 95.36
        total_payable="1450.00",
    )
    response = build_response(agreement(), None, inv, None)
    s = response.summary
    assert s.confirmed_arithmetic_overcharge == "95.36"
    assert s.conditional_disputed_gst == "62.82"
    assert s.potentially_disputed_amount == "507.18"
    assert Decimal("411.82") + Decimal("95.36") == Decimal(s.potentially_disputed_amount)
