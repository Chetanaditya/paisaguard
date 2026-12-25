"""Regression tests for manual-review findings OI-001, OI-002, OI-003.

Pure local logic only — no Sarvam calls (service-level recalculation and
deterministic response building; the conftest network/SDK guards also apply).
"""

from decimal import Decimal

from backend.app.config import Settings
from backend.app.offers import (
    Charge,
    ExtractedOffer,
    OfferAnalysisService,
    build_response,
)
from backend.app.sarvam_client import SarvamGateway


def offer_a(**overrides: object) -> ExtractedOffer:
    base: dict = dict(
        description="Smartphone Pixel 8 128GB",
        provider="Store A",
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


# ---------------- OI-001: negotiation script logic ----------------


def test_oi001_script_addresses_more_expensive_merchant() -> None:
    # A is expensive (32498.00), B is cheaper (31299.00): the script must ask
    # A's merchant to match/beat B — never the reverse.
    response = build_response(offer_a(), None, offer_b(), None, None)
    script = response.negotiation_script
    assert "your Offer A" in script
    assert "match or beat" in script
    assert "31299.00" in script  # the cheaper total to beat
    assert "your Offer B" not in script


def test_oi001_script_incorporates_conditional_opportunity() -> None:
    a = offer_a()
    a.charges[1].mandatory = "optional"
    response = build_response(a, None, offer_b(), None, None)
    script = response.negotiation_script
    assert "Extended warranty" in script
    assert "30999.00" in script  # revised A total if the optional charge is removed
    assert "optional and removed" in script


def test_oi001_script_for_equal_cost_offers() -> None:
    equal_b = offer_b(monthly_emi="2500")
    equal_b.charges = [
        Charge(kind="processing", label="Processing fee", amount="999",
               mandatory="mandatory", included_in_emi=False),
        Charge(kind="addon", label="Extended warranty", amount="1499",
               mandatory="unknown", included_in_emi=False),
    ]
    response = build_response(offer_a(), None, equal_b, None, None)
    assert response.comparison.cheaper_offer is None
    assert "same total payable" in response.negotiation_script
    assert "each merchant" in response.negotiation_script


def test_oi001_script_for_non_comparable_offers() -> None:
    response = build_response(offer_a(monthly_emi=None), None, offer_b(), None, None)
    script = response.negotiation_script
    assert "cannot declare a cheaper offer yet" in script
    assert "monthly EMI" in script  # names the missing figure
    assert "your Offer" not in script


# ---------------- OI-002: positive-savings convention ----------------


def test_oi002_savings_are_positive_and_never_negative() -> None:
    a = offer_a()
    a.charges[1].mandatory = "optional"
    response = build_response(a, None, offer_b(), None, None)
    saving = response.conditional_savings[0]
    assert saving.revised_total == "30999.00"
    assert saving.savings_vs_other_offer == "300.00"
    assert Decimal(saving.savings_vs_other_offer or "0") >= 0
    assert saving.additional_cost_vs_other_offer == "0.00"
    details = " ".join(f.detail for f in response.findings)
    assert "save 300.00" in details
    assert "-300" not in details


def test_oi002_additional_cost_reported_separately_when_still_dearer() -> None:
    a = offer_a()
    a.charges[1].mandatory = "optional"
    cheap_b = offer_b(monthly_emi="1000", charges=[])
    response = build_response(a, None, cheap_b, None, None)
    saving = response.conditional_savings[0]
    assert saving.revised_total == "30999.00"
    assert saving.savings_vs_other_offer == "0.00"
    assert saving.additional_cost_vs_other_offer == "18999.00"
    assert Decimal(saving.savings_vs_other_offer or "0") >= 0


# ---------------- OI-003: evidence provenance ----------------


def test_oi003_document_path_keeps_verified_findings() -> None:
    response = build_response(offer_a(), None, offer_b(), None, None)
    assert any(f.kind == "verified" for f in response.findings)
    assert not any(f.kind == "user_provided" for f in response.findings)


def test_oi003_corrected_charges_are_user_provided_not_verified() -> None:
    response = build_response(
        offer_a(), None, offer_b(), None, None, based_on_user_corrections=True
    )
    charge_findings = [
        f for f in response.findings if f.title.startswith("Offer A:") or f.title.startswith("Offer B:")
    ]
    assert charge_findings
    assert all(f.kind == "user_provided" for f in charge_findings)
    assert not any(f.kind == "verified" for f in response.findings)
    assert all("not independently verified" in f.detail for f in charge_findings)


def test_oi003_recalculate_preserves_genuine_evidence() -> None:
    settings = Settings(sarvam_api_key="test-dummy-key-not-real")
    service = OfferAnalysisService(SarvamGateway(settings), settings)
    evidence = {"documents": [{"page": 1, "text": "TOTAL 32498"}], "source_map": {"monthly_emi": {"page": 1}}}
    response = service.recalculate(
        offer_a(),
        offer_b(),
        None,
        source_evidence_a=evidence,
        source_evidence_b=evidence,
    )
    assert response.offer_a.source_evidence == evidence
    assert response.offer_b.source_evidence == evidence
    assert response.based_on_user_corrections is True
    assert not any(f.kind == "verified" for f in response.findings)
    assert any(f.kind == "user_provided" for f in response.findings)
