"""Offer Intelligence: extraction workflow + deterministic financial engine.

Sarvam Document AI extracts document evidence, the Sarvam LLM interprets
terms into structured fields (missing/ambiguous values stay explicit), and
all authoritative money math happens here with Decimal. The LLM never
produces totals. Findings and the negotiation script are generated
deterministically from the calculated figures, so no extra billable LLM
call is spent on narration.

Credit/resume safeguards live in :class:`OfferAnalysisService`:
explicit-submission-only execution, per-submission idempotency (a repeat
submission returns the cached result), per-document session caching by
content hash, resumable polling by job_id, and no automatic retries.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from pydantic import BaseModel, Field

from .config import Settings, get_settings
from .errors import ApiError, SarvamError
from .explanation_source import offer_source
from .explanations import Handle
from .money import (
    InvalidMoneyError,
    MissingFinancialValueError,
    parse_inr,
    round_money,
)
from .sarvam_client import SarvamGateway
from .schemas import FinancialExtractionRequest

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

ChargeKind = Literal["processing", "admin", "insurance", "tax", "discount", "addon", "other"]
_CHARGE_KINDS = {"processing", "admin", "insurance", "tax", "discount", "addon", "other"}
Mandatory = Literal["mandatory", "optional", "unknown"]


class Charge(BaseModel):
    kind: ChargeKind = "other"
    label: str
    amount: str  # decimal string; validated by the engine via parse_inr
    mandatory: Mandatory = "unknown"  # never assumed optional without evidence
    included_in_emi: bool | None = None  # None = unknown, blocks authoritative total
    source_excerpt: str | None = None


class ExtractedOffer(BaseModel):
    description: str | None = None
    provider: str | None = None
    cash_price: str | None = None
    financed_principal: str | None = None
    down_payment: str | None = None
    monthly_emi: str | None = None
    installments: int | None = None
    interest_rate_pct: str | None = None  # only when explicitly stated in the document
    charges: list[Charge] = Field(default_factory=list)
    extraction_warnings: list[str] = Field(default_factory=list)


class OfferCalculation(BaseModel):
    monthly_emi: str | None = None
    installments: int | None = None
    down_payment: str = "0.00"
    total_installments: str | None = None
    processing_fees: str = "0.00"
    additional_charges: str = "0.00"  # separately payable, excluding processing fees
    separately_payable_total: str = "0.00"
    total_payable: str | None = None  # None when essential data is missing/ambiguous
    additional_cost_vs_cash: str | None = None
    complete: bool = False
    missing_fields: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class Comparison(BaseModel):
    comparable: bool = False
    cheaper_offer: Literal["A", "B"] | None = None
    total_difference: str | None = None
    potential_savings: str | None = None
    emi_difference: str | None = None
    warnings: list[str] = Field(default_factory=list)


class Finding(BaseModel):
    kind: Literal["verified", "user_provided", "calculated", "uncertain", "conditional"]
    title: str
    detail: str


class ConditionalSaving(BaseModel):
    offer: Literal["A", "B"]
    charge_label: str
    amount: str
    revised_total: str | None = None
    # Positive-savings convention: savings are >= 0 and additional costs are
    # reported separately, so a saving is never shown as a negative number.
    savings_vs_other_offer: str | None = None
    additional_cost_vs_other_offer: str | None = None
    note: str


class OfferResult(BaseModel):
    extracted: ExtractedOffer
    calculation: OfferCalculation
    source_evidence: dict | None = None


class OfferAnalysisResponse(BaseModel):
    explanation_id: str | None = None
    offer_a: OfferResult
    offer_b: OfferResult
    comparison: Comparison
    findings: list[Finding] = Field(default_factory=list)
    conditional_savings: list[ConditionalSaving] = Field(default_factory=list)
    negotiation_questions: list[str] = Field(default_factory=list)
    negotiation_script: str = ""
    based_on_user_corrections: bool = False


class RecalculateRequest(BaseModel):
    explanation_id: Handle | None = None
    offer_a: ExtractedOffer
    offer_b: ExtractedOffer
    reference_cash_price: str | None = None
    # Original document evidence, echoed back by the client so genuine
    # source evidence is preserved across recalculations (OI-003). It is
    # never treated as verification of manually corrected values.
    source_evidence_a: dict | None = None
    source_evidence_b: dict | None = None


def _money_str(value: Decimal) -> str:
    return str(round_money(value))


def _try_money(value: str | None) -> Decimal | None:
    if value is None:
        return None
    try:
        return parse_inr(value)
    except (InvalidMoneyError, MissingFinancialValueError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Deterministic engine
# ---------------------------------------------------------------------------


def calculate_offer(
    offer: ExtractedOffer, reference_cash_price: str | None = None
) -> OfferCalculation:
    """Authoritative totals from extracted fields. No guessing.

    total_payable = down_payment + (monthly_emi x installments)
                    + charges explicitly payable separately
    Charges already included in the EMI are excluded (no double counting).
    A charge whose EMI inclusion is unknown makes the total non-authoritative.
    """
    warnings: list[str] = list(offer.extraction_warnings)
    missing: list[str] = []

    emi = _try_money(offer.monthly_emi)
    if emi is None:
        missing.append("monthly_emi")
        if offer.monthly_emi is not None:
            warnings.append("Monthly EMI value could not be interpreted.")
    installments = offer.installments
    if installments is None or installments <= 0:
        missing.append("installments")
        installments = None

    down_payment = _try_money(offer.down_payment) or Decimal("0")
    if offer.down_payment is not None and _try_money(offer.down_payment) is None:
        warnings.append("Down payment value could not be interpreted.")

    processing_fees = Decimal("0")
    additional_charges = Decimal("0")
    discounts_separate = Decimal("0")
    unknown_inclusion = False
    for charge in offer.charges:
        amount = _try_money(charge.amount)
        if amount is None:
            warnings.append(
                f"Charge '{charge.label}' amount could not be interpreted and was excluded."
            )
            missing.append(f"charge:{charge.label}")
            continue
        if charge.included_in_emi is True:
            continue  # already inside installment payments — never double-count
        if charge.included_in_emi is None:
            unknown_inclusion = True
            warnings.append(
                f"It is unclear whether '{charge.label}' ({_money_str(amount)}) "
                "is included in the EMI or payable separately."
            )
            continue
        if charge.kind == "discount":
            discounts_separate += amount
        elif charge.kind == "processing":
            processing_fees += amount
        else:
            additional_charges += amount
    processing_fees = round_money(processing_fees)
    additional_charges = round_money(additional_charges)
    separately_payable = round_money(processing_fees + additional_charges - discounts_separate)

    total_installments = (
        round_money(emi * installments) if emi is not None and installments else None
    )
    if unknown_inclusion:
        missing.append("charge_emi_inclusion")
    complete = total_installments is not None and not missing
    total_payable = (
        round_money(down_payment + total_installments + separately_payable)
        if complete and total_installments is not None
        else None
    )

    cash_reference = _try_money(reference_cash_price) or _try_money(offer.cash_price)
    additional_vs_cash = None
    if total_payable is not None and cash_reference is not None:
        additional_vs_cash = _money_str(Decimal(total_payable) - cash_reference)
    if offer.interest_rate_pct is None:
        warnings.append(
            "No interest rate was explicitly stated; none has been calculated or inferred."
        )

    return OfferCalculation(
        monthly_emi=_money_str(emi) if emi is not None else None,
        installments=installments,
        down_payment=_money_str(down_payment),
        total_installments=_money_str(total_installments) if total_installments else None,
        processing_fees=_money_str(processing_fees),
        additional_charges=_money_str(additional_charges),
        separately_payable_total=_money_str(separately_payable),
        total_payable=_money_str(Decimal(total_payable)) if total_payable is not None else None,
        additional_cost_vs_cash=additional_vs_cash,
        complete=complete,
        missing_fields=missing,
        warnings=warnings,
    )


def _description_tokens(text: str | None) -> set[str]:
    if not text:
        return set()
    stopwords = {"the", "and", "with", "for", "offer", "plan", "monthly"}
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in stopwords}


def compare_offers(
    offer_a: ExtractedOffer,
    offer_b: ExtractedOffer,
    calc_a: OfferCalculation,
    calc_b: OfferCalculation,
) -> Comparison:
    warnings: list[str] = []
    totals = (calc_a.total_payable, calc_b.total_payable)
    emi_diff = None
    if calc_a.monthly_emi and calc_b.monthly_emi:
        emi_diff = _money_str(
            abs(Decimal(calc_a.monthly_emi) - Decimal(calc_b.monthly_emi))
        )
    if calc_a.installments and calc_b.installments and calc_a.installments != calc_b.installments:
        warnings.append(
            f"Tenures differ ({calc_a.installments} vs {calc_b.installments} installments); "
            "compare total payable, not EMI alone."
        )
    tokens_a, tokens_b = _description_tokens(offer_a.description), _description_tokens(
        offer_b.description
    )
    descriptions_conflict = bool(tokens_a and tokens_b and not (tokens_a & tokens_b))
    if descriptions_conflict:
        warnings.append(
            "The product descriptions appear to differ, so these offers may not be like-for-like."
        )
    if totals[0] is None or totals[1] is None:
        warnings.append(
            "One or both offers are missing essential figures, so the difference "
            "between offers cannot be calculated authoritatively yet."
        )
        return Comparison(
            comparable=False,
            cheaper_offer=None,
            total_difference=None,
            potential_savings=None,
            emi_difference=emi_diff,
            warnings=warnings,
        )
    total_a, total_b = Decimal(totals[0]), Decimal(totals[1])
    difference = abs(total_a - total_b)
    return Comparison(
        comparable=not descriptions_conflict,
        cheaper_offer="A" if total_a < total_b else "B" if total_b < total_a else None,
        total_difference=_money_str(difference),
        potential_savings=_money_str(difference) if total_a != total_b else "0.00",
        emi_difference=emi_diff,
        warnings=warnings,
    )


def _conditional_savings(
    label: str,
    offer: ExtractedOffer,
    calc: OfferCalculation,
    other_calc: OfferCalculation,
) -> list[ConditionalSaving]:
    """Savings only from charges explicitly extracted as optional AND separate."""
    savings: list[ConditionalSaving] = []
    if calc.total_payable is None:
        return savings
    for charge in offer.charges:
        if charge.mandatory != "optional" or charge.included_in_emi is not False:
            continue
        amount = _try_money(charge.amount)
        if amount is None:
            continue
        revised = round_money(Decimal(calc.total_payable) - amount)
        savings_amount: Decimal | None = None
        additional_cost: Decimal | None = None
        if other_calc.total_payable is not None:
            diff = Decimal(other_calc.total_payable) - revised  # >0 means money saved
            savings_amount = diff if diff > 0 else Decimal("0")
            additional_cost = -diff if diff < 0 else Decimal("0")
        savings.append(
            ConditionalSaving(
                offer=label,  # type: ignore[arg-type]
                charge_label=charge.label,
                amount=_money_str(amount),
                revised_total=_money_str(revised),
                savings_vs_other_offer=_money_str(savings_amount) if savings_amount is not None else None,
                additional_cost_vs_other_offer=_money_str(additional_cost) if additional_cost is not None else None,
                note=(
                    "Conditional: applies only if this charge is confirmed optional "
                    "and actually removed. Not a guaranteed saving."
                ),
            )
        )
    return savings


def build_findings_and_negotiation(
    offer_a: ExtractedOffer,
    offer_b: ExtractedOffer,
    calc_a: OfferCalculation,
    calc_b: OfferCalculation,
    comparison: Comparison,
    conditional: list[ConditionalSaving],
    *,
    based_on_user_corrections: bool = False,
) -> tuple[list[Finding], list[str], str]:
    findings: list[Finding] = []
    questions: list[str] = []

    if comparison.comparable and comparison.cheaper_offer:
        cheaper = comparison.cheaper_offer
        total = calc_a.total_payable if cheaper == "A" else calc_b.total_payable
        findings.append(
            Finding(
                kind="calculated",
                title=f"Offer {cheaper} has the lower total payable amount",
                detail=(
                    f"Offer {cheaper} costs {total} in total, which is "
                    f"{comparison.total_difference} less than the other offer "
                    "once installments and separately payable charges are included."
                ),
            )
        )
        other_calc = calc_b if cheaper == "A" else calc_a
        cheaper_calc = calc_a if cheaper == "A" else calc_b
        if cheaper_calc.total_installments and other_calc.total_installments:
            inst_diff = Decimal(other_calc.total_installments) - Decimal(
                cheaper_calc.total_installments
            )
            fee_diff = Decimal(other_calc.separately_payable_total) - Decimal(
                cheaper_calc.separately_payable_total
            )
            findings.append(
                Finding(
                    kind="calculated",
                    title="Why it costs less",
                    detail=(
                        f"Installments contribute {_money_str(inst_diff)} of the difference and "
                        f"separately payable charges contribute {_money_str(fee_diff)}."
                    ),
                )
            )
        if comparison.emi_difference and comparison.emi_difference != "0.00":
            findings.append(
                Finding(
                    kind="calculated",
                    title="EMI vs actual total cost",
                    detail=(
                        f"The advertised EMIs differ by {comparison.emi_difference} per month, "
                        f"but the actual total-payable difference is {comparison.total_difference}. "
                        "Fees and add-ons payable separately decide the real gap."
                    ),
                )
            )

    for label, offer, calc in (("A", offer_a, calc_a), ("B", offer_b, calc_b)):
        for charge in offer.charges:
            amount = _try_money(charge.amount)
            if amount is None:
                continue
            where = (
                "included in the EMI"
                if charge.included_in_emi
                else "payable separately"
                if charge.included_in_emi is False
                else "EMI inclusion unclear"
            )
            if based_on_user_corrections:
                # Manually entered/corrected values are never presented as
                # independently verified document evidence (OI-003).
                findings.append(
                    Finding(
                        kind="user_provided",
                        title=f"Offer {label}: {charge.label}",
                        detail=(
                            f"Charge of {_money_str(amount)} ({charge.mandatory}, {where}), "
                            "as entered or corrected by you — not independently verified "
                            "against the document."
                        ),
                    )
                )
            else:
                findings.append(
                    Finding(
                        kind="verified",
                        title=f"Offer {label}: {charge.label}",
                        detail=(
                            f"Extracted charge of {_money_str(amount)} ({charge.mandatory}, {where})."
                            + (f' Source: "{charge.source_excerpt}"' if charge.source_excerpt else "")
                        ),
                    )
                )
            if charge.mandatory == "unknown":
                questions.append(
                    f"Offer {label}: is the '{charge.label}' of {_money_str(amount)} mandatory, "
                    "or can it be removed?"
                )
            if charge.included_in_emi is None:
                questions.append(
                    f"Offer {label}: is the '{charge.label}' of {_money_str(amount)} included "
                    "in the EMI, or payable separately?"
                )
        missing = [f for f in calc.missing_fields if f != "charge_emi_inclusion"]
        if missing:
            findings.append(
                Finding(
                    kind="uncertain",
                    title=f"Offer {label}: information still needed",
                    detail=(
                        "Missing or unclear: "
                        + ", ".join(missing)
                        + ". The total for this offer is not shown as authoritative until these are resolved."
                    ),
                )
            )
        if calc.additional_cost_vs_cash is not None:
            findings.append(
                Finding(
                    kind="calculated",
                    title=f"Offer {label}: cost above cash price",
                    detail=(
                        f"Paying in installments costs {_money_str(Decimal(calc.additional_cost_vs_cash))} "
                        "more than the cash reference price."
                    ),
                )
            )

    for saving in conditional:
        findings.append(
            Finding(
                kind="conditional",
                title=(
                    f"If the Offer {saving.offer} '{saving.charge_label}' is removed "
                    f"(saving {saving.amount})"
                ),
                detail=(
                    f"Revised Offer {saving.offer} total: {saving.revised_total}. "
                    + (
                        f"That would save {_money_str(Decimal(saving.savings_vs_other_offer))} "
                        "compared with the other offer. "
                        if saving.savings_vs_other_offer and Decimal(saving.savings_vs_other_offer) > 0
                        else f"That still costs {_money_str(Decimal(saving.additional_cost_vs_other_offer))} "
                        "more than the other offer. "
                        if saving.additional_cost_vs_other_offer and Decimal(saving.additional_cost_vs_other_offer) > 0
                        else ""
                    )
                    + "Conditional only — confirm the charge is optional first."
                ),
            )
        )

    questions.append(
        "Please confirm the total payable amount in writing, including every charge payable separately."
    )
    if not (offer_a.interest_rate_pct and offer_b.interest_rate_pct):
        questions.append(
            "What is the interest rate applied, and the total interest over the full tenure?"
        )
    questions.append("Can the processing fee be waived or reduced?")

    if comparison.comparable and comparison.cheaper_offer:
        # The script addresses the MORE EXPENSIVE merchant (OI-001): they are
        # the ones being asked to match or beat the cheaper offer.
        cheaper = comparison.cheaper_offer
        expensive = "B" if cheaper == "A" else "A"
        expensive_calc = calc_b if expensive == "B" else calc_a
        cheaper_calc = calc_b if cheaper == "B" else calc_a
        script = (
            f"I am comparing your Offer {expensive} with another offer. Your total payable amount "
            f"is {expensive_calc.total_payable}, versus {cheaper_calc.total_payable} for the other "
            f"offer — a difference of {comparison.total_difference}. "
            "Can you match or beat the other offer's total? Please also confirm in writing "
            "which charges are mandatory, which are optional, and what is included in the EMI "
            "versus payable separately."
        )
        for saving in conditional:
            if saving.offer != expensive or saving.revised_total is None:
                continue
            if Decimal(saving.revised_total) <= Decimal(cheaper_calc.total_payable or "0"):
                script += (
                    f" Specifically, if the '{saving.charge_label}' charge of {saving.amount} is "
                    f"optional and removed, your revised total would be {saving.revised_total}, "
                    "which beats the other offer — please confirm whether it can be removed."
                )
            else:
                script += (
                    f" Even removing the '{saving.charge_label}' charge of {saving.amount} would "
                    f"leave a revised total of {saving.revised_total}, still above the other offer, "
                    "so a further reduction would be needed as well."
                )
    elif (
        calc_a.total_payable is not None
        and calc_b.total_payable is not None
        and calc_a.total_payable == calc_b.total_payable
    ):
        script = (
            f"Both offers I am comparing come to the same total payable amount of "
            f"{calc_a.total_payable}. I am asking each merchant to improve their price: can you "
            "reduce your processing fees or add-on charges so that your total beats the other "
            "offer? Please confirm in writing which charges are mandatory, which are optional, "
            "and what is included in the EMI versus payable separately."
        )
    else:
        humanized: dict[str, str] = {
            "monthly_emi": "the monthly EMI",
            "installments": "the number of installments",
            "charge_emi_inclusion": "whether each charge is included in the EMI or payable separately",
        }
        missing_bits: list[str] = []
        for field in calc_a.missing_fields + calc_b.missing_fields:
            label = humanized.get(field)
            if label is None and field.startswith("charge:"):
                label = f"the amount of '{field.removeprefix('charge:')}'"
            if label and label not in missing_bits:
                missing_bits.append(label)
        need = (
            f" To compare properly I still need: {', '.join(missing_bits)}."
            if missing_bits
            else ""
        )
        script = (
            "I am comparing two offers but some figures are still unclear, so I cannot "
            "declare a cheaper offer yet." + need + " Please share a written breakup showing "
            "the EMI, tenure, down payment, and every charge payable separately, and confirm "
            "the total payable amount before I decide."
        )
    return findings, questions, script


def build_response(
    offer_a: ExtractedOffer,
    evidence_a: dict | None,
    offer_b: ExtractedOffer,
    evidence_b: dict | None,
    reference_cash_price: str | None,
    *,
    based_on_user_corrections: bool = False,
) -> OfferAnalysisResponse:
    calc_a = calculate_offer(offer_a, reference_cash_price)
    calc_b = calculate_offer(offer_b, reference_cash_price)
    comparison = compare_offers(offer_a, offer_b, calc_a, calc_b)
    conditional = _conditional_savings("A", offer_a, calc_a, calc_b) + _conditional_savings(
        "B", offer_b, calc_b, calc_a
    )
    findings, questions, script = build_findings_and_negotiation(
        offer_a,
        offer_b,
        calc_a,
        calc_b,
        comparison,
        conditional,
        based_on_user_corrections=based_on_user_corrections,
    )
    return OfferAnalysisResponse(
        offer_a=OfferResult(extracted=offer_a, calculation=calc_a, source_evidence=evidence_a),
        offer_b=OfferResult(extracted=offer_b, calculation=calc_b, source_evidence=evidence_b),
        comparison=comparison,
        findings=findings,
        conditional_savings=conditional,
        negotiation_questions=questions,
        negotiation_script=script,
        based_on_user_corrections=based_on_user_corrections,
    )


# ---------------------------------------------------------------------------
# Upload validation
# ---------------------------------------------------------------------------

_ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}
_SCALAR_FIELDS = [
    "description",
    "provider",
    "cash_price",
    "financed_principal",
    "down_payment",
    "monthly_emi",
    "installments",
    "interest_rate_pct",
    "charges",
]


def _magic_ok(filename: str, data: bytes) -> bool:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        return data.startswith(b"%PDF")
    if lower.endswith(".png"):
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if lower.endswith((".jpg", ".jpeg")):
        return data.startswith(b"\xff\xd8\xff")
    if lower.endswith(".webp"):
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


def validate_upload(filename: str, data: bytes, settings: Settings, field: str) -> None:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in _ALLOWED_EXTENSIONS:
        raise ApiError(
            422,
            "validation_error",
            f"{field}: unsupported file type. Upload a PDF or image (PNG, JPG, WEBP).",
            details={"field": field},
        )
    if not data:
        raise ApiError(
            422, "validation_error", f"{field}: file is empty.", details={"field": field}
        )
    if len(data) > settings.max_upload_bytes:
        raise ApiError(
            422,
            "validation_error",
            f"{field}: file exceeds the maximum size of {settings.max_upload_bytes} bytes.",
            details={"field": field},
        )
    if not _magic_ok(filename, data):
        raise ApiError(
            422,
            "validation_error",
            f"{field}: file content does not match its type.",
            details={"field": field},
        )


def _text_from_results(results: dict) -> str:
    """Collect document text from standard Document AI results.

    Parse (digitise) results nest text as documents -> pages -> blocks;
    older/flat shapes carry text at document level. Only text actually
    present is used — no coordinates or provenance are fabricated when
    source metadata is unavailable (OI-004).
    """
    parts: list[str] = []

    def first_text(container: dict) -> None:
        for key in ("text", "content", "markdown"):
            value = container.get(key)
            if isinstance(value, str) and value.strip():
                parts.append(value)
                return

    for doc in results.get("documents") or []:
        if not isinstance(doc, dict):
            continue
        first_text(doc)
        for page in doc.get("pages") or []:
            if not isinstance(page, dict):
                continue
            first_text(page)
            for block in page.get("blocks") or []:
                if isinstance(block, dict):
                    first_text(block)
                elif isinstance(block, str) and block.strip():
                    parts.append(block)
    result = results.get("result")
    if isinstance(result, dict):
        parts.append(json.dumps(result, ensure_ascii=False))
    elif isinstance(result, str):
        parts.append(result)
    text = "\n".join(parts).strip()
    return text[:60_000] if text else json.dumps(results, ensure_ascii=False)[:60_000]


def _offer_from_extraction(values: dict) -> ExtractedOffer:
    warnings: list[str] = []

    def money_field(name: str) -> str | None:
        raw = values.get(name)
        if raw is None:
            return None
        try:
            return _money_str(parse_inr(str(raw), field=name))
        except (InvalidMoneyError, MissingFinancialValueError, TypeError):
            warnings.append(f"Extracted {name} value could not be interpreted and was left blank.")
            return None

    installments_raw = values.get("installments")
    installments: int | None = None
    if installments_raw is not None:
        try:
            installments = int(str(installments_raw).strip())
        except ValueError:
            warnings.append("Extracted number of installments could not be interpreted.")

    charges: list[Charge] = []
    raw_charges = values.get("charges")
    if isinstance(raw_charges, str):
        try:
            raw_charges = json.loads(raw_charges)
        except json.JSONDecodeError:
            raw_charges = None
            warnings.append("Extracted charges list could not be interpreted.")
    if isinstance(raw_charges, list):
        for index, item in enumerate(raw_charges):
            if not isinstance(item, dict):
                warnings.append(f"Charge {index + 1} was malformed and skipped.")
                continue
            label = str(item.get("label") or "").strip()
            amount_raw = item.get("amount")
            if not label or amount_raw is None:
                warnings.append(f"Charge {index + 1} was incomplete and skipped.")
                continue
            try:
                amount = _money_str(parse_inr(str(amount_raw), field=f"charges[{index}].amount"))
            except (InvalidMoneyError, MissingFinancialValueError, TypeError):
                warnings.append(f"Charge '{label}' amount could not be interpreted and was skipped.")
                continue
            mandatory = item.get("mandatory") if item.get("mandatory") in ("mandatory", "optional") else "unknown"
            included = item.get("included_in_emi")
            kind = item.get("kind") if item.get("kind") in _CHARGE_KINDS else "other"
            charges.append(
                Charge(
                    kind=kind,
                    label=label,
                    amount=amount,
                    mandatory=mandatory,
                    included_in_emi=included if isinstance(included, bool) else None,
                    source_excerpt=str(item["source_excerpt"])[:300] if item.get("source_excerpt") else None,
                )
            )

    def text_field(name: str) -> str | None:
        raw = values.get(name)
        return str(raw).strip()[:500] if isinstance(raw, str) and raw.strip() else None

    return ExtractedOffer(
        description=text_field("description"),
        provider=text_field("provider"),
        cash_price=money_field("cash_price"),
        financed_principal=money_field("financed_principal"),
        down_payment=money_field("down_payment"),
        monthly_emi=money_field("monthly_emi"),
        installments=installments,
        interest_rate_pct=text_field("interest_rate_pct"),
        charges=charges,
        extraction_warnings=warnings,
    )


# ---------------------------------------------------------------------------
# Workflow service (session-scoped caches only — nothing is persisted)
# ---------------------------------------------------------------------------


class OfferAnalysisService:
    def __init__(self, gateway: SarvamGateway, settings: Settings) -> None:
        self._gateway = gateway
        self._settings = settings
        self._results_by_submission: dict[str, OfferAnalysisResponse] = {}
        self._inflight: set[str] = set()
        self._job_by_hash: dict[str, str] = {}
        self._offer_by_hash: dict[str, tuple[ExtractedOffer, dict | None]] = {}

    def _extract_one(
        self, data: bytes, filename: str, *, resume_job_id: str | None
    ) -> tuple[ExtractedOffer, dict | None]:
        digest = hashlib.sha256(data).hexdigest()
        cached = self._offer_by_hash.get(f"extraction-v2:{digest}")
        if cached is not None:
            logger.info("offer docai reused from session cache filename=%s", filename)
            return cached

        job_id = resume_job_id or self._job_by_hash.get(digest)
        if not job_id:
            job = self._gateway.submit_parse_document(data, filename, output_format="json")
            job_id = job.job_id
            self._job_by_hash[digest] = job_id  # resumable even if polling times out
        results = self._gateway.poll_document(job_id)
        text = _text_from_results(results)
        if not text.strip():
            raise SarvamError.invalid_response()
        extraction = self._gateway.extract_financial_fields(
            FinancialExtractionRequest(
                text=text,
                fields=_SCALAR_FIELDS,
                instruction=(
                    "charges must be a JSON array of objects with keys kind "
                    "(processing|admin|insurance|tax|discount|addon|other), label, amount, "
                    "mandatory (mandatory|optional|unknown), included_in_emi (true|false|null), "
                    "source_excerpt. Interest rate only if explicitly stated, else null. "
                    "Return the provider exactly as headed at the top of the document. "
                    "Amounts may be preceded by a corrupted currency glyph (shown as a block "
                    "character); read the numeric value that follows it."
                ),
            )
        )
        offer = _offer_from_extraction(extraction.values)
        self._offer_by_hash[f"extraction-v2:{digest}"] = (offer, results)
        return offer, results

    def analyze(
        self,
        file_a: tuple[str, bytes],
        file_b: tuple[str, bytes],
        *,
        reference_cash_price: str | None = None,
        submission_id: str | None = None,
        job_a: str | None = None,
        job_b: str | None = None,
    ) -> OfferAnalysisResponse:
        if submission_id:
            completed = self._results_by_submission.get(submission_id)
            if completed is not None:
                return completed  # duplicate submission: no new billable calls
            if submission_id in self._inflight:
                raise ApiError(
                    409,
                    "duplicate_submission",
                    "This analysis is already in progress. Please wait for it to finish.",
                )
            self._inflight.add(submission_id)
        try:
            validate_upload(file_a[0], file_a[1], self._settings, "file_a")
            validate_upload(file_b[0], file_b[1], self._settings, "file_b")
            offer_a, evidence_a = self._extract_one(file_a[1], file_a[0], resume_job_id=job_a)
            offer_b, evidence_b = self._extract_one(file_b[1], file_b[0], resume_job_id=job_b)
            response = build_response(
                offer_a, evidence_a, offer_b, evidence_b, reference_cash_price
            )
            if submission_id:
                self._results_by_submission[submission_id] = response
            return response
        finally:
            if submission_id:
                self._inflight.discard(submission_id)

    def recalculate(
        self,
        offer_a: ExtractedOffer,
        offer_b: ExtractedOffer,
        reference_cash_price: str | None,
        source_evidence_a: dict | None = None,
        source_evidence_b: dict | None = None,
    ) -> OfferAnalysisResponse:
        """Deterministic recomputation only — no Document AI, no LLM calls.

        Genuine document evidence supplied by the client is preserved in
        the response, but corrected fields are reported as user-provided,
        never as verified extraction (OI-003).
        """
        return build_response(
            offer_a,
            source_evidence_a,
            offer_b,
            source_evidence_b,
            reference_cash_price,
            based_on_user_corrections=True,
        )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

router = APIRouter(prefix="/api/offers", tags=["offers"])


def get_offer_service(request: Request) -> OfferAnalysisService:
    return request.app.state.offer_service  # type: ignore[no-any-return]


@router.post("/analyze", response_model=OfferAnalysisResponse)
def analyze_offers(
    request: Request,
    file_a: UploadFile = File(...),
    file_b: UploadFile = File(...),
    reference_cash_price: str | None = Form(default=None),
    submission_id: str | None = Form(default=None),
    job_a: str | None = Form(default=None),
    job_b: str | None = Form(default=None),
    service: OfferAnalysisService = Depends(get_offer_service),
) -> OfferAnalysisResponse:
    result = service.analyze(
        (file_a.filename or "offer-a.pdf", file_a.file.read()),
        (file_b.filename or "offer-b.pdf", file_b.file.read()),
        reference_cash_price=reference_cash_price or None,
        submission_id=submission_id or None,
        job_a=job_a or None,
        job_b=job_b or None,
    )
    handle = request.app.state.explanations.publish("offers", offer_source(result))
    return result.model_copy(update={"explanation_id": handle})


@router.post("/recalculate", response_model=OfferAnalysisResponse)
def recalculate_offers(
    request: Request,
    payload: RecalculateRequest,
    service: OfferAnalysisService = Depends(get_offer_service),
) -> OfferAnalysisResponse:
    result = service.recalculate(
        payload.offer_a,
        payload.offer_b,
        payload.reference_cash_price,
        source_evidence_a=payload.source_evidence_a,
        source_evidence_b=payload.source_evidence_b,
    )
    handle = request.app.state.explanations.publish("offers", offer_source(result), payload.explanation_id)
    return result.model_copy(update={"explanation_id": handle})
