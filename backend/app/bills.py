"""Bill Intelligence: agreement-vs-invoice verification.

Sarvam Document AI extracts evidence, the Sarvam LLM structures it, and all
money math is deterministic Decimal here. Findings distinguish confirmed
arithmetic errors (calculated) from charges merely absent from the agreement
(conditional — never automatically "unauthorized"), and from missing or
ambiguous information (uncertain). The dispute message is generated
deterministically from validated findings; no extra LLM call is spent.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from decimal import Decimal, InvalidOperation
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from pydantic import BaseModel, Field

from .config import Settings
from .errors import ApiError, SarvamError
from .explanation_source import bill_source
from .explanations import Handle
from .money import InvalidMoneyError, MissingFinancialValueError, format_inr, parse_inr, round_money
from .offers import _money_str, _text_from_results, _try_money, validate_upload
from .sarvam_client import SarvamGateway
from .schemas import FinancialExtractionRequest

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

ChargeKind = Literal["plan", "addon", "service", "discount", "credit", "tax", "other"]
FindingKind = Literal["verified", "user_provided", "calculated", "uncertain", "conditional"]
FindingCategory = Literal[
    "charge_difference",
    "unexpected_charge",
    "duplicate_charge",
    "missing_charge",
    "discount_missing",
    "subtotal_error",
    "tax_error",
    "total_error",
    "tax_on_disputed_charges",
    "tax_rate_mismatch",
    "amount_conflict",
    "service_identity_uncertain",
    "provider_mismatch",
    "billing_period_mismatch",
    "missing_information",
    "matches_agreement",
]

_KINDS = {"plan", "addon", "service", "discount", "credit", "tax", "other"}


class BillCharge(BaseModel):
    kind: ChargeKind = "other"
    label: str
    amount: str  # decimal string (extended line amount), validated by engine
    quantity: str | None = None
    source_excerpt: str | None = None


class ExtractedAgreement(BaseModel):
    provider: str | None = None
    customer: str | None = None
    account_reference: str | None = None
    service_description: str | None = None
    # Label of the explicitly labelled recurring plan charge in the source
    # (e.g. "Monthly broadband plan"), recovered deterministically when
    # unambiguous. Distinct from service_description (the service itself).
    base_plan_label: str | None = None
    billing_period: str | None = None
    validity: str | None = None
    monthly_plan_charge: str | None = None
    agreed_charges: list[BillCharge] = Field(default_factory=list)
    discounts: list[BillCharge] = Field(default_factory=list)
    tax_rate_pct: str | None = None
    extraction_warnings: list[str] = Field(default_factory=list)


class ExtractedInvoice(BaseModel):
    provider: str | None = None
    customer: str | None = None
    account_reference: str | None = None
    billing_period: str | None = None
    line_items: list[BillCharge] = Field(default_factory=list)
    subtotal: str | None = None
    discount_total: str | None = None
    tax_rate_pct: str | None = None
    tax_amount: str | None = None
    total_payable: str | None = None
    extraction_warnings: list[str] = Field(default_factory=list)


class ChargeComparison(BaseModel):
    label: str
    agreed_amount: str | None = None
    invoiced_amount: str | None = None
    difference: str | None = None  # invoiced - agreed, when both known
    status: Literal[
        "matched", "amount_differs", "amount_unknown", "identity_uncertain",
        "amount_conflict", "unexpected", "duplicate", "missing_from_invoice",
    ]


class BillFinding(BaseModel):
    kind: FindingKind
    category: FindingCategory
    title: str
    detail: str
    amount: str | None = None
    evidence: list[str] = Field(default_factory=list)


class BillSummary(BaseModel):
    billed_subtotal: str | None = None
    expected_subtotal: str | None = None
    billed_tax: str | None = None
    # Mathematically correct GST at the invoice rate on the billed taxable
    # base (BI-008 decomposition: actual vs correct-on-billed vs expected).
    correct_tax_on_billed_subtotal: str | None = None
    expected_tax: str | None = None
    # GST attributable to genuinely disputed pre-tax charges only. Never
    # includes arithmetic tax errors, which are reported separately.
    conditional_disputed_gst: str | None = None
    tax_rate_pct: str | None = None
    actual_billed_amount: str | None = None
    expected_payable_amount: str | None = None
    confirmed_arithmetic_overcharge: str = "0.00"
    potentially_disputed_amount: str | None = None
    comparable: bool = False
    warnings: list[str] = Field(default_factory=list)


class BillResultSide(BaseModel):
    source_evidence: dict | None = None


class BillAnalysisResponse(BaseModel):
    explanation_id: str | None = None
    agreement: ExtractedAgreement
    invoice: ExtractedInvoice
    agreement_evidence: dict | None = None
    invoice_evidence: dict | None = None
    summary: BillSummary
    charge_comparison: list[ChargeComparison] = Field(default_factory=list)
    findings: list[BillFinding] = Field(default_factory=list)
    negotiation_questions: list[str] = Field(default_factory=list)
    dispute_message: str = ""
    based_on_user_corrections: bool = False


class BillRecalculateRequest(BaseModel):
    explanation_id: Handle | None = None
    agreement: ExtractedAgreement
    invoice: ExtractedInvoice
    source_evidence_a: dict | None = None
    source_evidence_b: dict | None = None


# ---------------------------------------------------------------------------
# Normalisation helpers
# ---------------------------------------------------------------------------


def _norm_label(label: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", label.lower()))


def _label_key(label: str) -> str:
    return _norm_label(label).replace(" ", "")


def _tokens(text: str | None) -> set[str]:
    if not text:
        return set()
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2}


def _parse_rate(value: str | None) -> Decimal | None:
    if value is None:
        return None
    try:
        rate = parse_inr(str(value).replace("%", ""), field="tax_rate_pct")
    except (InvalidMoneyError, MissingFinancialValueError, TypeError):
        return None
    return rate if rate >= 0 else None


def _charge_amount(charge: BillCharge) -> Decimal | None:
    return _try_money(charge.amount)


# Deterministic service synonyms (BI-015): equivalent descriptions such as
# "Monthly broadband plan" and "Monthly internet subscription" normalise to
# the same canonical tokens. Shared by canonical construction and matching.
_SERVICE_SYNONYMS = {
    "internet": "broadband",
    "subscription": "plan",
    "package": "plan",
    "month": "monthly",
}


def _service_tokens(text: str | None) -> set[str]:
    return {_SERVICE_SYNONYMS.get(token, token) for token in _tokens(text)}


def _labels_equivalent(a: str, b: str) -> bool:
    """Label equivalence for charge matching (BI-005/BI-015).

    Equivalent when synonym-normalised token sets are equal, or one is a
    subset of the other with at least two shared tokens (e.g. "Fiber 100
    Mbps" vs "Fiber 100 Mbps plan"). Amount equality alone never matches.
    """
    tokens_a, tokens_b = _service_tokens(a), _service_tokens(b)
    if not tokens_a or not tokens_b:
        return bool(_label_key(a)) and _label_key(a) == _label_key(b)
    if tokens_a == tokens_b:
        return True
    shared = tokens_a & tokens_b
    return len(shared) >= 2 and (tokens_a <= tokens_b or tokens_b <= tokens_a)


_GENERIC_SERVICE_TOKENS = {"plan", "monthly", "broadband"}


def _plausible_rename(agreed: BillCharge, item: BillCharge) -> bool:
    """A renamed-service candidate that equivalence cannot prove (BI-015).

    Plausible-but-unproven pairing requires corroboration: a shared
    meaningful token (plus kind adjacency or equal amounts), or exact-kind
    plus equal amount plus some token overlap. Price or generic words
    (plan/monthly/broadband) alone never suffice.
    """
    overlap = _service_tokens(agreed.label) & _service_tokens(item.label)
    meaningful_overlap = overlap - _GENERIC_SERVICE_TOKENS
    exact_kind = item.kind == agreed.kind
    plan_adjacent = agreed.kind == "plan" and item.kind in ("plan", "other", "service")
    agreed_amount = _charge_amount(agreed)
    item_amount = _charge_amount(item)
    amount_equal = agreed_amount is not None and item_amount is not None and item_amount == agreed_amount
    return bool(
        (meaningful_overlap and (exact_kind or plan_adjacent or amount_equal))
        or (exact_kind and amount_equal and overlap)
    )


def _find_plausible_rename(
    agreed: BillCharge, invoice: ExtractedInvoice, matched: set[int]
) -> int | None:
    for i, item in enumerate(invoice.line_items):
        if i in matched or item.kind == "tax":
            continue
        if _plausible_rename(agreed, item):
            return i
    return None


_PROVIDER_GENERIC = {
    "broadband", "internet", "telecom", "telecommunications", "communications",
    "communication", "network", "networks", "services", "service", "solutions",
    "solution", "technologies", "technology", "systems", "system", "digital",
    "connectivity",
}
_PROVIDER_SUFFIXES = {
    "pvt", "private", "ltd", "limited", "llp", "llc", "inc", "corp",
    "corporation", "co", "company", "pty", "gmbh", "plc",
}


def _provider_identity(name: str | None) -> str:
    """Provider identity string with generic/legal words removed (BI-014).

    "NetFiber Broadband Pvt. Ltd." and "Net-Fiber Broadband" both reduce to
    "netfiber"; "SkyLink Broadband" reduces to "skylink" — shared industry
    words never establish identity.
    """
    if not name:
        return ""
    tokens = [
        token
        for token in re.findall(r"[a-z0-9]+", name.lower())
        if token not in _PROVIDER_GENERIC and token not in _PROVIDER_SUFFIXES
    ]
    return "".join(tokens)


def _provider_status(agreement: ExtractedAgreement, invoice: ExtractedInvoice) -> str:
    """'match' | 'mismatch' | 'unknown' (missing/ambiguous identity)."""
    identity_a = _provider_identity(agreement.provider)
    identity_b = _provider_identity(invoice.provider)
    if not identity_a or not identity_b:
        return "unknown"
    return "match" if identity_a == identity_b else "mismatch"


def _find_invoice_match(
    agreed: BillCharge, invoice: ExtractedInvoice, matched: set[int]
) -> int | None:
    candidates = [i for i in range(len(invoice.line_items)) if i not in matched]
    key = _label_key(agreed.label)
    for i in candidates:
        if _label_key(invoice.line_items[i].label) == key:
            return i
    for i in candidates:
        if _labels_equivalent(invoice.line_items[i].label, agreed.label):
            return i
    # No kind+amount fallback: same kind and price without label equivalence
    # is at most a plausible rename (handled as identity_uncertain upstream),
    # never established equivalence on price alone.
    return None


# ---------------------------------------------------------------------------
# Deterministic engine
# ---------------------------------------------------------------------------


def _canonical_agreed_charges(agreement: ExtractedAgreement) -> list[BillCharge]:
    """Single canonical list of agreed recurring charges (BI-010).

    Used for BOTH charge matching and expected-subtotal calculation so the
    two paths can never diverge. Includes the monthly base plan (from
    ``monthly_plan_charge``/``service_description``) plus every distinct
    agreed additional charge. The base plan is synthesised only when it is
    not already represented in ``agreed_charges`` (by plan kind or an
    equivalent label) — amount equality alone never merges charges.
    """
    charges = [
        c for c in agreement.agreed_charges if c.kind not in ("discount", "credit", "tax")
    ]
    plan_amount = _try_money(agreement.monthly_plan_charge)
    description = agreement.service_description
    # BI-024: prefer the explicitly labelled plan-charge name recovered from
    # source evidence over the free-text service description.
    identity_label = agreement.base_plan_label or description
    # BI-013: preserve known service identity even when its price could not
    # be extracted — synthesise with an empty amount (unknown, never zero)
    # so the invoice line is recognised rather than branded "unexpected".
    if plan_amount is not None or description:
        represented = any(
            charge.kind == "plan"
            or (bool(description) and _labels_equivalent(charge.label, description or ""))
            or (
                bool(agreement.base_plan_label)
                and _labels_equivalent(charge.label, agreement.base_plan_label or "")
            )
            for charge in charges
        )
        if not represented:
            charges = [
                BillCharge(
                    kind="plan",
                    label=identity_label or "Monthly plan charge",
                    amount=_money_str(plan_amount) if plan_amount is not None else "",
                )
            ] + charges
    return charges


def _base_plan_charge(agreement: ExtractedAgreement) -> BillCharge | None:
    """The agreed charge representing the base plan, when explicitly listed."""
    description = agreement.service_description
    base_label = agreement.base_plan_label
    for charge in agreement.agreed_charges:
        if charge.kind in ("discount", "credit", "tax"):
            continue
        if charge.kind == "plan" or (
            bool(description) and _labels_equivalent(charge.label, description or "")
        ) or (
            bool(base_label) and _labels_equivalent(charge.label, base_label or "")
        ):
            return charge
    return None


def _base_plan_conflict(agreement: ExtractedAgreement) -> tuple[Decimal, Decimal] | None:
    """(monthly_plan_charge, agreed base charge) when they disagree (BI-012)."""
    monthly = _try_money(agreement.monthly_plan_charge)
    base = _base_plan_charge(agreement)
    if monthly is None or base is None:
        return None
    agreed_amount = _charge_amount(base)
    if agreed_amount is None or agreed_amount == monthly:
        return None
    return (monthly, agreed_amount)


def _base_plan_ambiguous(agreement: ExtractedAgreement) -> bool:
    """Monthly price exists but its identity vs listed charges is unclear (BI-011).

    True when a non-plan agreed charge could plausibly be the renamed base
    plan (same amount + shared service terminology): synthesizing the base
    plan alongside it might double-count the same service.
    """
    monthly = _try_money(agreement.monthly_plan_charge)
    if monthly is None or _base_plan_charge(agreement) is not None:
        return False
    description = agreement.service_description
    if not description:
        return False
    return any(
        charge.kind in ("plan", "other")
        and _charge_amount(charge) is not None
        and _charge_amount(charge) == monthly
        and bool(_service_tokens(charge.label) & _service_tokens(description))
        for charge in agreement.agreed_charges
        if charge.kind not in ("discount", "credit", "tax")
    )


def _expected_subtotal(agreement: ExtractedAgreement) -> tuple[Decimal | None, Decimal]:
    """(expected pre-tax subtotal, documented discounts). None when unsupported."""
    documented_discounts = Decimal("0")
    for charge in agreement.discounts:
        amount = _charge_amount(charge)
        if amount is not None:
            documented_discounts += amount
    for charge in agreement.agreed_charges:
        if charge.kind in ("discount", "credit"):
            amount = _charge_amount(charge)
            if amount is not None:
                documented_discounts += amount
    # BI-013: an agreed charge with an unknown price makes the expected
    # subtotal unsupported — never silently drop it (and never treat
    # unknown as zero; a genuine "0.00" parses and counts normally).
    # BI-011/BI-012: conflicting or ambiguously identified base-plan amounts
    # withhold the expected subtotal instead of silently picking one.
    if _base_plan_conflict(agreement) is not None or _base_plan_ambiguous(agreement):
        return None, documented_discounts
    canonical_amounts = [_charge_amount(c) for c in _canonical_agreed_charges(agreement)]
    if not canonical_amounts or any(amount is None for amount in canonical_amounts):
        return None, documented_discounts
    items_total = sum((a for a in canonical_amounts if a is not None), Decimal("0"))
    return round_money(items_total - documented_discounts), round_money(documented_discounts)


def _invoice_discounts_applied(invoice: ExtractedInvoice) -> Decimal:
    explicit = _try_money(invoice.discount_total)
    if explicit is not None:
        return explicit
    total = Decimal("0")
    for item in invoice.line_items:
        if item.kind in ("discount", "credit"):
            amount = _charge_amount(item)
            if amount is not None:
                total += amount
    return round_money(total)


def build_response(
    agreement: ExtractedAgreement,
    agreement_evidence: dict | None,
    invoice: ExtractedInvoice,
    invoice_evidence: dict | None,
    *,
    based_on_user_corrections: bool = False,
) -> BillAnalysisResponse:
    warnings: list[str] = list(agreement.extraction_warnings) + list(invoice.extraction_warnings)
    findings: list[BillFinding] = []
    questions: list[str] = []

    charge_kind: FindingKind = "user_provided" if based_on_user_corrections else "verified"
    provenance_note = (
        "as entered or corrected by you — not independently verified against the document"
        if based_on_user_corrections
        else "as extracted from the document"
    )

    def item_evidence(charge: BillCharge) -> list[str]:
        return [charge.source_excerpt] if charge.source_excerpt else []

    # ---- matching agreed vs invoiced charges ------------------------------
    comparisons: list[ChargeComparison] = []
    matched_invoice: set[int] = set()

    expected_subtotal, documented_discounts = _expected_subtotal(agreement)
    invoice_rate = _parse_rate(invoice.tax_rate_pct)
    agreement_rate = _parse_rate(agreement.tax_rate_pct)
    tax_rate = invoice_rate or agreement_rate
    # BI-027 completeness gate: without extracted invoice lines, cross-document
    # verification is unavailable (distinct from a confirmed zero overcharge).
    lines_reliable = bool(invoice.line_items)

    # BI-005/BI-010: matching uses the same canonical charge list as the
    # expected-subtotal calculation (see _canonical_agreed_charges).
    effective_agreed = _canonical_agreed_charges(agreement)

    # BI-014: provider identity gates all cross-document comparison.
    provider_status = _provider_status(agreement, invoice)
    cross_doc_ok = provider_status == "match"

    # BI-011/BI-012: conflicting or ambiguous base-plan amounts are surfaced
    # explicitly; neither amount is silently treated as authoritative.
    conflict = _base_plan_conflict(agreement)
    base_charge = _base_plan_charge(agreement)
    if conflict is not None:
        monthly_amt, agreed_amt = conflict
        findings.append(
            BillFinding(
                kind="uncertain",
                category="amount_conflict",
                title="Conflicting agreed base plan amounts",
                detail=(
                    f"The agreement states a monthly plan charge of {_money_str(monthly_amt)} but lists "
                    f"the base plan at {_money_str(agreed_amt)}. Neither amount is treated as "
                    "authoritative and the expected total is withheld until this is confirmed."
                    + (" (amounts as entered or corrected by you)" if based_on_user_corrections else "")
                ),
                amount=_money_str(abs(monthly_amt - agreed_amt)),
                evidence=item_evidence(base_charge) if base_charge is not None else [],
            )
        )
        questions.append(
            f"Please confirm the correct agreed monthly plan amount: {_money_str(monthly_amt)} "
            f"as monthly charge, or {_money_str(agreed_amt)} as listed in the agreement?"
        )
    elif _base_plan_ambiguous(agreement):
        findings.append(
            BillFinding(
                kind="uncertain",
                category="amount_conflict",
                title="Base plan identity is ambiguous",
                detail=(
                    "A separately listed agreed charge could be the same service as the monthly "
                    "base plan under a different description. Including both might double-count "
                    "one service, so the expected total is withheld until this is clarified."
                ),
            )
        )
        questions.append(
            "Please confirm whether the separately listed agreed charge is the same service as "
            "the monthly base plan, or a distinct additional service."
        )

    for agreed in effective_agreed:
        agreed_amount = _charge_amount(agreed)
        # BI-018: the conflicted base plan's agreed amount is authoritative
        # from neither source — its comparison row withholds both fields.
        is_conflicted_base = (
            conflict is not None and base_charge is not None and agreed is base_charge
        )
        match_index = _find_invoice_match(agreed, invoice, matched_invoice)
        if match_index is None:
            # BI-015: a plausible renamed service is acknowledged as uncertain
            # instead of contradictory missing + unexpected findings.
            rename_index = (
                _find_plausible_rename(agreed, invoice, matched_invoice) if cross_doc_ok else None
            )
            if rename_index is not None:
                matched_invoice.add(rename_index)
                renamed = invoice.line_items[rename_index]
                renamed_amount = _charge_amount(renamed)
                comparisons.append(
                    ChargeComparison(
                        label=agreed.label,
                        agreed_amount=_money_str(agreed_amount) if agreed_amount is not None else None,
                        invoiced_amount=_money_str(renamed_amount) if renamed_amount is not None else None,
                        difference=None,
                        status="identity_uncertain",
                    )
                )
                findings.append(
                    BillFinding(
                        kind="uncertain",
                        category="service_identity_uncertain",
                        title=f"Possible renamed service: {agreed.label}",
                        detail=(
                            f"'{renamed.label}' on the invoice may be the same service as agreed "
                            f"'{agreed.label}' under a different description, but equivalence "
                            "cannot be established reliably, so no monetary difference is "
                            "calculated for this pair."
                        ),
                        evidence=item_evidence(agreed) + item_evidence(renamed),
                    )
                )
                questions.append(
                    f"Please confirm whether '{renamed.label}' on the invoice is the same service "
                    f"as '{agreed.label}' in the agreement."
                )
                continue
            comparisons.append(
                ChargeComparison(
                    label=agreed.label,
                    agreed_amount=None if is_conflicted_base else (_money_str(agreed_amount) if agreed_amount is not None else None),
                    invoiced_amount=None,
                    difference=None,
                    status="amount_conflict" if is_conflicted_base else "missing_from_invoice",
                )
            )
            if cross_doc_ok and lines_reliable and not is_conflicted_base:
                findings.append(
                    BillFinding(
                        kind=charge_kind,
                        category="missing_charge",
                        title=f"Agreed charge not billed: {agreed.label}",
                        detail=(
                            f"The agreement includes '{agreed.label}'"
                            + (f" ({_money_str(agreed_amount)})" if agreed_amount is not None else "")
                            + f", but no matching line appears on the invoice ({provenance_note})."
                        ),
                        amount=_money_str(agreed_amount) if agreed_amount is not None else None,
                        evidence=item_evidence(agreed),
                    )
                )
            continue
        matched_invoice.add(match_index)
        invoiced = invoice.line_items[match_index]
        invoiced_amount = _charge_amount(invoiced)
        if is_conflicted_base:
            comparisons.append(
                ChargeComparison(
                    label=agreed.label,
                    agreed_amount=None,
                    invoiced_amount=_money_str(invoiced_amount) if invoiced_amount is not None else None,
                    difference=None,
                    status="amount_conflict",
                )
            )
            continue
        if agreed_amount is None or invoiced_amount is None:
            unknown_agreed = agreed_amount is None
            comparisons.append(
                ChargeComparison(
                    label=agreed.label,
                    agreed_amount=_money_str(agreed_amount) if agreed_amount is not None else None,
                    invoiced_amount=_money_str(invoiced_amount) if invoiced_amount is not None else None,
                    difference=None,
                    status="amount_unknown" if unknown_agreed else "amount_differs",
                )
            )
            if unknown_agreed:
                # BI-013: service recognised, price unknown — uncertain, never
                # an unexpected-charge or authorization challenge.
                if cross_doc_ok:
                    findings.append(
                        BillFinding(
                            kind="uncertain",
                            category="charge_difference",
                            title=f"Agreed price missing: {agreed.label}",
                            detail=(
                                f"'{agreed.label}' is recognised from the agreement, but its agreed "
                                "price could not be read from the extracted agreement, so no monetary "
                                "difference is calculated for this charge."
                            ),
                            evidence=item_evidence(agreed) + item_evidence(invoiced),
                        )
                    )
                    questions.append(
                        f"Please confirm the agreed price for '{agreed.label}' as stated in the agreement."
                    )
            elif cross_doc_ok:
                findings.append(
                    BillFinding(
                        kind="uncertain",
                        category="charge_difference",
                        title=f"Charge amount unclear: {agreed.label}",
                        detail="The invoiced amount could not be interpreted, so no difference is calculated for this charge.",
                        evidence=item_evidence(agreed) + item_evidence(invoiced),
                    )
                )
            continue
        diff = round_money(invoiced_amount - agreed_amount)
        if diff == 0:
            comparisons.append(
                ChargeComparison(
                    label=agreed.label,
                    agreed_amount=_money_str(agreed_amount),
                    invoiced_amount=_money_str(invoiced_amount),
                    difference="0.00",
                    status="matched",
                )
            )
        else:
            comparisons.append(
                ChargeComparison(
                    label=agreed.label,
                    agreed_amount=_money_str(agreed_amount),
                    invoiced_amount=_money_str(invoiced_amount),
                    difference=_money_str(diff),
                    status="amount_differs",
                )
            )
            # BI-012: suppressed for the conflicted base plan (already surfaced
            # as an amount conflict). BI-016: corrected values are never
            # described as what the agreement states.
            if cross_doc_ok and not is_conflicted_base:
                if based_on_user_corrections:
                    detail = (
                        f"Agreed {_money_str(agreed_amount)} (as entered or corrected by you) "
                        f"but invoiced {_money_str(invoiced_amount)} "
                        f"— a difference of {_money_str(diff)}."
                    )
                    question = (
                        f"Please explain why '{agreed.label}' is billed at {_money_str(invoiced_amount)} "
                        f"when the corrected agreed amount you provided is {_money_str(agreed_amount)} "
                        "(please confirm this matches your agreement)."
                    )
                else:
                    detail = (
                        f"Agreed {_money_str(agreed_amount)} but invoiced {_money_str(invoiced_amount)} "
                        f"— a difference of {_money_str(diff)}."
                    )
                    question = (
                        f"Please explain why '{agreed.label}' is billed at {_money_str(invoiced_amount)} "
                        f"when the agreement states {_money_str(agreed_amount)}."
                    )
                findings.append(
                    BillFinding(
                        kind="calculated",
                        category="charge_difference",
                        title=f"Charge differs from agreement: {agreed.label}",
                        detail=detail,
                        amount=_money_str(diff),
                        evidence=item_evidence(agreed) + item_evidence(invoiced),
                    )
                )
                questions.append(question)

    seen_keys: dict[str, int] = {}
    for index, item in enumerate(invoice.line_items):
        if item.kind in ("tax",):
            continue
        key = _label_key(item.label)
        seen_keys[key] = seen_keys.get(key, 0) + 1
        if index in matched_invoice:
            continue
        amount = _charge_amount(item)
        is_duplicate = seen_keys[key] > 1
        comparisons.append(
            ChargeComparison(
                label=item.label,
                agreed_amount=None,
                invoiced_amount=_money_str(amount) if amount is not None else None,
                difference=_money_str(amount) if amount is not None else None,
                status="duplicate" if is_duplicate else "unexpected",
            )
        )
        if is_duplicate:
            findings.append(
                BillFinding(
                    kind="conditional",
                    category="duplicate_charge",
                    title=f"Possible duplicate charge: {item.label}",
                    detail=(
                        f"'{item.label}' appears more than once on the invoice"
                        + (f" (amount {_money_str(amount)})" if amount is not None else "")
                        + f" ({provenance_note}). If this is a genuine duplicate, "
                        "the extra copy is included in the potentially disputed amount — "
                        "please confirm whether two separate services were supplied."
                    ),
                    amount=_money_str(amount) if amount is not None else None,
                    evidence=item_evidence(item),
                )
            )
            questions.append(
                f"Please confirm whether '{item.label}' was supplied twice, or remove the duplicate charge."
            )
        elif cross_doc_ok and lines_reliable:
            # BI-014: cross-provider invoice lines are not characterised
            # against another provider's agreement. BI-027: unreliable
            # extraction never yields unsupported unexpected-charge claims.
            findings.append(
                BillFinding(
                    kind="conditional",
                    category="unexpected_charge",
                    title=f"Charge not in the agreement: {item.label}",
                    detail=(
                        f"'{item.label}'"
                        + (f" ({_money_str(amount)})" if amount is not None else "")
                        + " does not appear in the service agreement"
                        + f" ({provenance_note}). Absence from the agreement does not by itself prove "
                        "Clarification is needed before treating it as disputed."
                    ),
                    amount=_money_str(amount) if amount is not None else None,
                    evidence=item_evidence(item),
                )
            )
            questions.append(
                f"Please explain the '{item.label}' charge"
                + (f" of {_money_str(amount)}" if amount is not None else "")
                + " — when was this service agreed, and can supporting authorization be shared?"
            )

    # ---- documented discounts ---------------------------------------------
    invoice_discounts = _invoice_discounts_applied(invoice)
    if cross_doc_ok and lines_reliable and documented_discounts > 0 and invoice_discounts < documented_discounts:
        shortfall = round_money(documented_discounts - invoice_discounts)
        findings.append(
            BillFinding(
                kind="calculated",
                category="discount_missing",
                title="Documented discount not fully applied",
                detail=(
                    (
                        f"Discounts/credits totalling {_money_str(documented_discounts)} "
                        "(as entered or corrected by you), but the invoice applies "
                        f"{_money_str(invoice_discounts)}. "
                        if based_on_user_corrections
                        else f"The agreement documents discounts/credits totalling {_money_str(documented_discounts)}, "
                        f"but the invoice applies {_money_str(invoice_discounts)}. "
                    )
                    + f"Shortfall: {_money_str(shortfall)} (plus its tax effect, included in the gap below)."
                ),
                amount=_money_str(shortfall),
            )
        )
        questions.append(
            "Please confirm the documented discount/credit and apply any missing amount to this invoice."
        )

    # ---- subtotal / tax / total arithmetic --------------------------------
    computed_line_sum = round_money(
        sum(
            (
                amount
                for item in invoice.line_items
                if item.kind not in ("tax", "discount", "credit")
                and (amount := _charge_amount(item)) is not None
            ),
            Decimal("0"),
        )
    )
    stated_subtotal = _try_money(invoice.subtotal)
    tax_line_sum = round_money(
        sum(
            (
                amount
                for item in invoice.line_items
                if item.kind == "tax" and (amount := _charge_amount(item)) is not None
            ),
            Decimal("0"),
        )
    )
    stated_tax = _try_money(invoice.tax_amount)
    if stated_tax is None and tax_line_sum > 0:
        stated_tax = tax_line_sum
    stated_total = _try_money(invoice.total_payable)

    confirmed_overcharge = Decimal("0")

    if stated_subtotal is not None and invoice.line_items:
        subtotal_diff = round_money(stated_subtotal - computed_line_sum)
        if subtotal_diff != 0:
            findings.append(
                BillFinding(
                    kind="calculated",
                    category="subtotal_error",
                    title="Invoice subtotal does not match its line items",
                    detail=(
                        f"Stated subtotal {_money_str(stated_subtotal)} vs line items totalling "
                        f"{_money_str(computed_line_sum)} — difference {_money_str(subtotal_diff)}. "
                        "This is an arithmetic discrepancy in the invoice itself."
                    ),
                    amount=_money_str(abs(subtotal_diff)),
                )
            )
            questions.append("Please correct the subtotal so it matches the sum of the line items.")
            if subtotal_diff > 0:
                confirmed_overcharge += subtotal_diff

    # BI-008: three distinct GST quantities — actual billed GST,
    # mathematically correct GST on the billed taxable base, and expected
    # GST on the agreed base (below). Arithmetic tax discrepancies are
    # measured against the invoice's own rate on its own taxable base.
    billed_taxable_base = (
        round_money(stated_subtotal - invoice_discounts) if stated_subtotal is not None else None
    )
    correct_tax_on_billed: Decimal | None = None
    if billed_taxable_base is not None and invoice_rate is not None:
        correct_tax_on_billed = round_money(billed_taxable_base * invoice_rate / Decimal("100"))
    if correct_tax_on_billed is not None and stated_tax is not None:
        tax_diff = round_money(stated_tax - correct_tax_on_billed)
        if tax_diff != 0:
            findings.append(
                BillFinding(
                    kind="calculated",
                    category="tax_error",
                    title="GST amount does not match the stated tax rate",
                    detail=(
                        f"At {invoice_rate}% on the billed taxable subtotal {_money_str(billed_taxable_base)}, "
                        f"GST should be {_money_str(correct_tax_on_billed)}, but the invoice shows "
                        f"{_money_str(stated_tax)} — difference {_money_str(tax_diff)}."
                    ),
                    amount=_money_str(abs(tax_diff)),
                )
            )
            questions.append("Please share the GST calculation breakup and correct the tax amount.")
            if tax_diff > 0:
                confirmed_overcharge += tax_diff
    if tax_rate is None:
        warnings.append("No tax rate could be determined from either document; expected tax is not calculated.")

    if stated_total is not None and stated_subtotal is not None and stated_tax is not None:
        implied_total = round_money(stated_subtotal + stated_tax - invoice_discounts)
        total_diff = round_money(stated_total - implied_total)
        if total_diff != 0:
            findings.append(
                BillFinding(
                    kind="calculated",
                    category="total_error",
                    title="Invoice total does not match subtotal plus tax",
                    detail=(
                        f"Stated total {_money_str(stated_total)} vs subtotal + tax - discounts "
                        f"({_money_str(implied_total)}) — difference {_money_str(total_diff)}."
                    ),
                    amount=_money_str(abs(total_diff)),
                )
            )
            questions.append("Please correct the invoice total so it matches the subtotal, tax and discounts shown.")
            if total_diff > 0:
                confirmed_overcharge += total_diff

    # ---- expected vs billed ------------------------------------------------
    expected_tax_rate = agreement_rate or invoice_rate
    expected_tax: Decimal | None = None
    if expected_subtotal is not None and expected_tax_rate is not None:
        expected_tax = round_money(expected_subtotal * expected_tax_rate / Decimal("100"))
    expected_total = (
        round_money(expected_subtotal + expected_tax)
        if expected_subtotal is not None and expected_tax is not None
        else None
    )
    billed_total = stated_total
    if billed_total is None and stated_subtotal is not None and stated_tax is not None:
        billed_total = round_money(stated_subtotal + stated_tax - invoice_discounts)

    # BI-014: cross-provider (or unverifiable-provider) document pairs are
    # never comparable, whatever customer/account details they share.
    comparable = (
        expected_total is not None
        and billed_total is not None
        and provider_status == "match"
        and lines_reliable
    )
    potentially_disputed: Decimal | None = None
    conditional_disputed_gst: Decimal | None = None
    if comparable:
        gap = round_money(billed_total - expected_total)  # type: ignore[operator]
        potentially_disputed = gap if gap > 0 else Decimal("0")
        # BI-008: conditional GST = tax rate × genuinely disputed pre-tax
        # base (billed taxable base − expected base). Arithmetic tax errors
        # (actual vs correct-on-billed, above) are a separate component and
        # are never reclassified as conditional. When agreement and invoice
        # rates differ, decomposition is withheld as unsupported.
        rates_differ = (
            invoice_rate is not None
            and agreement_rate is not None
            and invoice_rate != agreement_rate
        )
        if rates_differ:
            warnings.append(
                f"Tax rates differ (agreement {agreement_rate}%, invoice {invoice_rate}%); "
                "GST on disputed charges is not decomposed."
            )
            findings.append(
                BillFinding(
                    kind="uncertain",
                    category="tax_rate_mismatch",
                    title="Agreement and invoice GST rates differ",
                    detail=(
                        f"The agreement states GST at {agreement_rate}% but the invoice uses "
                        f"{invoice_rate}%. Which rate applies cannot be determined from the "
                        "documents alone, so GST on disputed charges is not decomposed. "
                        "Ask the provider to confirm the applicable rate."
                    ),
                )
            )
            questions.append(
                "Please confirm the applicable GST rate and why it differs from the agreement."
            )
        elif tax_rate is not None and billed_taxable_base is not None and expected_subtotal is not None:
            conditional_disputed_gst = round_money(
                tax_rate * max(billed_taxable_base - expected_subtotal, Decimal("0")) / Decimal("100")
            )
            if potentially_disputed > 0 and conditional_disputed_gst > 0:
                findings.append(
                    BillFinding(
                        kind="conditional",
                        category="tax_on_disputed_charges",
                        title="GST charged on the disputed portion",
                        detail=(
                            f"GST at {tax_rate}% on disputed pre-tax charges of "
                            f"{_money_str(billed_taxable_base - expected_subtotal)} comes to "
                            f"{_money_str(conditional_disputed_gst)}, included in the potentially "
                            "disputed amount. Any GST arithmetic error is reported separately "
                            "above and is not part of this conditional component."
                        ),
                        amount=_money_str(conditional_disputed_gst),
                    )
                )
        if conditional_disputed_gst is None and not rates_differ:
            conditional_disputed_gst = Decimal("0")
    elif not lines_reliable:
        findings.append(
            BillFinding(
                kind="uncertain",
                category="missing_information",
                title="Invoice line items could not be extracted",
                detail=(
                    "The invoice charges could not be reliably extracted from the document, so "
                    "agreement charges cannot be verified as present or missing and no disputed "
                    "amount is calculated. This is unavailable verification, not a confirmed "
                    "zero overcharge. Arithmetic checks on stated totals (if any) are listed separately."
                ),
            )
        )
        questions.append(
            "Please provide a clear copy of the invoice showing each charge line, subtotal, tax and total."
        )
    elif expected_total is None or billed_total is None:
        findings.append(
            BillFinding(
                kind="uncertain",
                category="missing_information",
                title="Expected payable amount cannot be confirmed yet",
                detail=(
                    "Essential agreement or invoice figures are missing or ambiguous, so no "
                    "authoritative expected total or disputed amount is calculated. "
                    "Confirmed arithmetic errors (if any) are still listed separately."
                ),
            )
        )
        questions.append(
            "Please share the agreed recurring charges and tax treatment in writing so the invoice can be verified."
        )

    # ---- provider / period mismatches --------------------------------------
    if provider_status == "mismatch":
        findings.append(
            BillFinding(
                kind="uncertain",
                category="provider_mismatch",
                title="Provider names differ between documents",
                detail=(
                    f"Agreement provider '{agreement.provider}' vs invoice provider '{invoice.provider}'. "
                    "These appear to be different providers (shared industry words such as "
                    "'broadband' do not establish identity), so charges are not compared across "
                    "the documents and no disputed amount is calculated. Identical customer or "
                    "account details do not override a clear provider mismatch."
                ),
            )
        )
        warnings.append(
            "Provider names differ between the agreement and the invoice; comparison withheld."
        )
    elif provider_status == "unknown":
        findings.append(
            BillFinding(
                kind="uncertain",
                category="provider_mismatch",
                title="Provider identity missing or ambiguous",
                detail=(
                    "A provider identity could not be established from one or both documents "
                    "(missing, or only generic industry wording), so the documents cannot be "
                    "established as comparable. No cross-document amounts are calculated."
                ),
            )
        )
        warnings.append(
            "Provider identity is missing or ambiguous; comparability cannot be established."
        )
    period_a = _tokens(agreement.billing_period) | _tokens(agreement.validity)
    period_b = _tokens(invoice.billing_period)
    if period_a and period_b and not (period_a & period_b):
        findings.append(
            BillFinding(
                kind="uncertain",
                category="billing_period_mismatch",
                title="Billing periods appear not to align",
                detail=(
                    f"Agreement period/validity '{agreement.billing_period or agreement.validity}' vs "
                    f"invoice period '{invoice.billing_period}'. Confirm the invoice falls within the "
                    "agreement's validity before relying on the comparison."
                ),
            )
        )
        warnings.append("Billing period/validity could not be matched between the documents.")

    if comparable and potentially_disputed == 0 and not any(
        f.category in ("charge_difference", "unexpected_charge", "duplicate_charge",
                       "missing_charge", "discount_missing", "subtotal_error", "tax_error",
                       "total_error", "service_identity_uncertain", "amount_conflict")
        for f in findings
    ):
        findings.append(
            BillFinding(
                kind="verified" if not based_on_user_corrections else "user_provided",
                category="matches_agreement",
                title="Invoice matches the agreement",
                detail=(
                    f"Billed total {_money_str(billed_total)} equals the expected payable amount "
                    f"from the agreement ({provenance_note}). No discrepancy was found."
                ),
                amount="0.00",
            )
        )

    # BI-017: agreement-derived totals are not presented as expected amounts
    # for an unrelated/unverifiable provider; invoice-side figures remain.
    provider_matched = provider_status == "match"
    summary = BillSummary(
        billed_subtotal=_money_str(stated_subtotal) if stated_subtotal is not None else None,
        expected_subtotal=(
            _money_str(expected_subtotal)
            if expected_subtotal is not None and provider_matched
            else None
        ),
        billed_tax=_money_str(stated_tax) if stated_tax is not None else None,
        correct_tax_on_billed_subtotal=(
            _money_str(correct_tax_on_billed) if correct_tax_on_billed is not None else None
        ),
        expected_tax=(
            _money_str(expected_tax) if expected_tax is not None and provider_matched else None
        ),
        conditional_disputed_gst=(
            _money_str(conditional_disputed_gst) if conditional_disputed_gst is not None else None
        ),
        tax_rate_pct=str(tax_rate) if tax_rate is not None else None,
        actual_billed_amount=_money_str(billed_total) if billed_total is not None else None,
        expected_payable_amount=(
            _money_str(expected_total) if expected_total is not None and provider_matched else None
        ),
        confirmed_arithmetic_overcharge=_money_str(confirmed_overcharge),
        potentially_disputed_amount=_money_str(potentially_disputed) if potentially_disputed is not None else None,
        comparable=comparable,
        # BI-028: identical warnings (often raised independently for both
        # documents) are shown once; distinct warnings are preserved.
        warnings=list(dict.fromkeys(warnings)),
    )

    dispute_message = _build_dispute_message(
        agreement, invoice, summary, findings, comparisons, based_on_user_corrections,
    )
    return BillAnalysisResponse(
        agreement=agreement,
        invoice=invoice,
        agreement_evidence=agreement_evidence,
        invoice_evidence=invoice_evidence,
        summary=summary,
        # BI-017: no cross-document charge pairing for mismatched/unverifiable
        # providers — invoice figures survive via summary/findings/evidence.
        # BI-027: likewise withheld when invoice extraction is unreliable.
        charge_comparison=comparisons if provider_matched and lines_reliable else [],
        findings=findings,
        negotiation_questions=questions,
        dispute_message=dispute_message,
        based_on_user_corrections=based_on_user_corrections,
    )


def _build_dispute_message(
    agreement: ExtractedAgreement,
    invoice: ExtractedInvoice,
    summary: BillSummary,
    findings: list[BillFinding],
    comparisons: list[ChargeComparison],
    based_on_user_corrections: bool = False,
) -> str:
    """Describe the net comparison separately from invoice arithmetic."""
    categories = {f.category for f in findings}
    if summary.comparable and categories == {"matches_agreement"}:
        return ""

    mismatch = "provider_mismatch" in categories
    provider = invoice.provider or (None if mismatch else agreement.provider)
    customer = invoice.customer or (None if mismatch else agreement.customer)
    greeting = f"Dear {provider} support team," if provider else "Dear support team,"
    closing = f"Thank you,\n{customer}" if customer else "Thank you."
    period = f" for {invoice.billing_period}" if invoice.billing_period else ""
    account = f" (account {invoice.account_reference})" if invoice.account_reference else ""
    opening = f"Please review my invoice{period}{account}."
    if based_on_user_corrections:
        opening += " I used my corrected figures for this review."
    actual = summary.actual_billed_amount
    expected = summary.expected_payable_amount
    if actual is not None:
        opening += f" The invoice total is {format_inr(actual)}."
    if mismatch:
        opening += " Please verify the provider identity and confirm the correct provider for this account."
    elif summary.comparable and expected is not None:
        opening += f" I expected to pay {format_inr(expected)}."
    else:
        opening += " Please confirm the itemised charges and GST so I can verify the amount due."

    points = []
    additional = []
    for row in comparisons:
        billed = row.invoiced_amount
        agreed = row.agreed_amount
        label = row.label
        if billed is not None:
            label += f" ({format_inr(billed)})"
        if row.status == "duplicate":
            points.append(f"{label} appears more than once. Does each entry cover a separate service?")
        elif mismatch or not invoice.line_items:
            continue
        elif row.status == "unexpected":
            additional.append(label)
        elif row.status == "missing_from_invoice":
            price = f" ({format_inr(agreed)})" if agreed is not None else ""
            points.append(f"{row.label}{price} is missing from the invoice. Was it waived or deferred?")
        elif row.status == "amount_unknown":
            points.append(f"Please confirm the agreed price for {label}.")
        elif row.status == "identity_uncertain":
            points.append(f"Was {row.label} billed under a different name?")
        elif row.status == "amount_differs":
            if row.difference is None or agreed is None or billed is None:
                points.append(f"Please confirm the amount billed for {row.label}.")
            else:
                difference = Decimal(row.difference)
                direction = "lower" if difference < 0 else "higher"
                points.append(
                    f"{label} is {format_inr(abs(difference))} {direction} "
                    f"than the {format_inr(agreed)} I expected."
                )

    if additional:
        points.extend(additional)

    for finding in findings:
        amount = f" of {format_inr(finding.amount)}" if finding.amount is not None else ""
        if finding.category == "subtotal_error":
            points.append(f"Please reconcile the difference{amount} between the line items and subtotal.")
        elif finding.category == "total_error":
            points.append(f"Please reconcile the difference{amount} in the total after discounts and GST.")
        elif finding.category == "tax_error":
            correct = summary.correct_tax_on_billed_subtotal
            if correct is not None and summary.billed_tax is not None:
                direction = "lower" if Decimal(summary.billed_tax) < Decimal(correct) else "higher"
                points.append(
                    f"GST of {format_inr(summary.billed_tax)} is {direction} than "
                    f"the {format_inr(correct)} calculated at the invoice rate."
                )
        elif mismatch:
            continue
        elif finding.category == "discount_missing":
            points.append(f"Please check the discount shortfall{amount}.")
        elif finding.category == "amount_conflict":
            points.append("Please confirm which monthly plan and price apply.")
        elif finding.category == "tax_rate_mismatch":
            points.append("Please explain why the GST rate differs from the agreement.")
        elif finding.category == "billing_period_mismatch":
            points.append("Please confirm which billing period this invoice covers.")

    paragraphs = [greeting, opening]
    if points:
        bullets = "\n".join(f"- {point}" for point in points)
        paragraphs.append(f"I would appreciate clarification on the following:\n{bullets}")
        if additional:
            paragraphs.append("Please explain the additional charges and share any approval records.")

    confirmed = Decimal(summary.confirmed_arithmetic_overcharge)
    if confirmed > 0:
        paragraphs.append(f"Please correct the confirmed arithmetic overcharge of {format_inr(confirmed)}.")
    if not mismatch and summary.potentially_disputed_amount is not None:
        net = Decimal(summary.potentially_disputed_amount)
        if net > confirmed:
            remainder = net - confirmed
            if confirmed:
                request = f"The remaining {format_inr(remainder)} depends on whether the charges apply"
            else:
                request = f"The net difference is {format_inr(net)}"
            if "tax_on_disputed_charges" in categories and summary.conditional_disputed_gst is not None:
                request += f", including {format_inr(summary.conditional_disputed_gst)} in GST"
            request += ". Please issue a revised invoice if any charges are incorrect."
            if confirmed:
                request += f" The total difference is {format_inr(net)}."
            paragraphs.append(request)
        elif actual is not None and expected is not None and Decimal(actual) < Decimal(expected):
            paragraphs.append("The total is below what I expected. Please confirm whether any balance remains due.")

    return "\n\n".join([*paragraphs, closing])


# ---------------------------------------------------------------------------
# LLM extraction mapping
# ---------------------------------------------------------------------------


def _charges_from_values(raw: object, warnings: list[str], field: str) -> list[BillCharge]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            warnings.append(f"Extracted {field} list could not be interpreted.")
            return []
    charges: list[BillCharge] = []
    if not isinstance(raw, list):
        return charges
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            warnings.append(f"{field} entry {index + 1} was malformed and skipped.")
            continue
        label = str(item.get("label") or "").strip()
        amount_raw = item.get("amount")
        if not label or amount_raw is None:
            warnings.append(f"{field} entry {index + 1} was incomplete and skipped.")
            continue
        try:
            amount = _money_str(parse_inr(str(amount_raw), field=f"{field}[{index}].amount"))
        except (InvalidMoneyError, MissingFinancialValueError, TypeError):
            warnings.append(f"Charge '{label}' amount could not be interpreted and was skipped.")
            continue
        kind = item.get("kind") if item.get("kind") in _KINDS else "other"
        quantity = item.get("quantity")
        charges.append(
            BillCharge(
                kind=kind,
                label=label,
                amount=amount,
                quantity=str(quantity)[:50] if quantity is not None else None,
                source_excerpt=str(item["source_excerpt"])[:300] if item.get("source_excerpt") else None,
            )
        )
    return charges


def _money_field(values: dict, name: str, warnings: list[str]) -> str | None:
    raw = values.get(name)
    if raw is None:
        return None
    try:
        return _money_str(parse_inr(str(raw), field=name))
    except (InvalidMoneyError, MissingFinancialValueError, TypeError):
        warnings.append(f"Extracted {name} value could not be interpreted and was left blank.")
        return None


def _text_field(values: dict, name: str) -> str | None:
    raw = values.get(name)
    return str(raw).strip()[:500] if isinstance(raw, str) and raw.strip() else None


def _agreement_from_values(values: dict) -> ExtractedAgreement:
    warnings: list[str] = []
    return ExtractedAgreement(
        provider=_text_field(values, "provider"),
        customer=_text_field(values, "customer"),
        account_reference=_text_field(values, "account_reference"),
        service_description=_text_field(values, "service_description"),
        billing_period=_text_field(values, "billing_period"),
        validity=_text_field(values, "validity"),
        monthly_plan_charge=_money_field(values, "monthly_plan_charge", warnings),
        agreed_charges=_charges_from_values(values.get("agreed_charges"), warnings, "agreed_charges"),
        discounts=_charges_from_values(values.get("discounts"), warnings, "discounts"),
        tax_rate_pct=_text_field(values, "tax_rate_pct"),
        extraction_warnings=warnings,
    )


def _invoice_from_values(values: dict) -> ExtractedInvoice:
    warnings: list[str] = []
    return ExtractedInvoice(
        provider=_text_field(values, "provider"),
        customer=_text_field(values, "customer"),
        account_reference=_text_field(values, "account_reference"),
        billing_period=_text_field(values, "billing_period"),
        line_items=_charges_from_values(values.get("line_items"), warnings, "line_items"),
        subtotal=_money_field(values, "subtotal", warnings),
        discount_total=_money_field(values, "discount_total", warnings),
        tax_rate_pct=_text_field(values, "tax_rate_pct"),
        tax_amount=_money_field(values, "tax_amount", warnings),
        total_payable=_money_field(values, "total_payable", warnings),
        extraction_warnings=warnings,
    )


_AGREEMENT_FIELDS = [
    "provider", "customer", "account_reference", "service_description",
    "billing_period", "validity", "monthly_plan_charge", "agreed_charges",
    "discounts", "tax_rate_pct",
]
_INVOICE_FIELDS = [
    "provider", "customer", "account_reference", "billing_period",
    "line_items", "subtotal", "discount_total", "tax_rate_pct",
    "tax_amount", "total_payable",
]
_CHARGE_INSTRUCTION = (
    "Charge lists must be JSON arrays of objects with keys kind "
    "(plan|addon|service|discount|credit|tax|other), label, amount (extended line amount), "
    "quantity (if stated, else null), source_excerpt. Use null for any field not stated."
)


# ---------------------------------------------------------------------------
# Deterministic source-text recovery (live-extraction fixes BI-019..BI-022)
#
# The LLM sometimes returns null/unsupported values for explicitly labelled
# fields. These helpers recover ONLY values unambiguously labelled in the
# extracted document text itself; conflicting candidates stay blank with a
# warning. Original evidence text is never modified — recovery reads a copy
# of the text for validation and labelled-value lookup only.
# ---------------------------------------------------------------------------

_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _format_rate(rate: Decimal) -> str:
    return str(int(rate)) if rate == rate.to_integral_value() else str(rate.normalize())


def _source_amount_values(text: str) -> set[Decimal]:
    values: set[Decimal] = set()
    for match in re.finditer(r"\d[\d,]*\.\d{2}|\d[\d,]*", text):
        try:
            values.add(Decimal(match.group(0).replace(",", "")))
        except InvalidOperation:
            continue
    return values


def _provider_supported(provider: str, text: str) -> bool:
    identity = _provider_identity(provider)
    if not identity:
        return False
    haystack = re.sub(r"[^a-z0-9]", "", text.lower())
    return identity in haystack


def _recover_provider(text: str) -> str | None:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for index, line in enumerate(lines[:6]):
        upper = line.upper()
        if "SYNTHETIC" in upper or ":" in line:
            continue
        if any(t in upper for t in ("SERVICE AGREEMENT", "TAX INVOICE", "PURCHASE QUOTATION")) and len(line.split()) <= 4:
            continue
        alpha = [c for c in line if c.isalpha()]
        if not alpha:
            continue
        upper_ratio = sum(c.isupper() for c in alpha) / len(alpha)
        if upper_ratio >= 0.6 and len(line.split()) <= 6:
            return line
        # Title-case heading directly above a document-type title line.
        if index + 1 < len(lines) and any(
            t in lines[index + 1].upper() for t in ("AGREEMENT", "INVOICE", "QUOTATION")
        ) and not any(ch.isdigit() for ch in line):
            return line
    return None


def _gst_candidates(text: str) -> set[Decimal]:
    candidates: set[Decimal] = set()
    for match in re.finditer(
        r"(?i)(?<![a-z])gst\s*(?:\([^)]*\))?\s*(?:at\s*)?:?\s*(\d+(?:\.\d+)?)\s*%", text
    ):
        candidates.add(Decimal(match.group(1)))
    for match in re.finditer(r"(?i)(\d+(?:\.\d+)?)\s*%\s*(?<![a-z])gst", text):
        candidates.add(Decimal(match.group(1)))
    cgst = re.search(r"(?i)cgst[^0-9%]*(\d+(?:\.\d+)?)\s*%", text)
    sgst = re.search(r"(?i)sgst[^0-9%]*(\d+(?:\.\d+)?)\s*%", text)
    if cgst and sgst:
        candidates.add(Decimal(cgst.group(1)) + Decimal(sgst.group(1)))
    return candidates


def _recover_tax(model: object, text: str, warnings: list[str]) -> None:
    candidates = _gst_candidates(text)
    current = _parse_rate(getattr(model, "tax_rate_pct", None))
    if len(candidates) == 1:
        recovered = next(iter(candidates))
        if current != recovered:
            if current is not None:
                warnings.append(
                    "Tax rate in extraction was not supported by the document text; "
                    "recovered from the stated GST rate."
                )
            model.tax_rate_pct = _format_rate(recovered)  # type: ignore[attr-defined]
    elif len(candidates) > 1 and current not in candidates:
        warnings.append(
            "Multiple GST rates appear in the document text; tax rate left blank."
        )
        model.tax_rate_pct = None  # type: ignore[attr-defined]


def _recover_billing_period(model: object, text: str, warnings: list[str]) -> None:
    source_dates = set(_DATE_RE.findall(text))
    labelled_match = re.search(r"(?im)^\s*billing period\s*:\s*(.+?)\s*$", text)
    labelled = labelled_match.group(1).strip() if labelled_match else None
    current = getattr(model, "billing_period", None)
    current_dates = _DATE_RE.findall(current or "")
    if current and current_dates and set(current_dates) <= source_dates:
        return
    if labelled and _DATE_RE.findall(labelled) and set(_DATE_RE.findall(labelled)) <= source_dates:
        if current and current_dates:
            warnings.append(
                "Billing period in extraction did not match the document text; "
                "recovered the labelled billing period."
            )
        model.billing_period = labelled  # type: ignore[attr-defined]
    elif current and current_dates:
        warnings.append(
            "Billing period in extraction could not be verified against the document text."
        )
        model.billing_period = None  # type: ignore[attr-defined]


def _labelled_plan_lines(text: str) -> list[tuple[str, Decimal]]:
    """(label, amount) pairs from explicitly labelled plan-charge lines."""
    found: list[tuple[str, Decimal]] = []
    for line in text.splitlines():
        if ":" not in line:
            continue
        label, rest = line.split(":", 1)
        lowered = label.lower()
        # Never treat a GST-inclusive payable total as the pre-tax plan price.
        if "payable" in lowered or "protection" in lowered or "plan" not in lowered:
            continue
        match = re.search(r"\d[\d,]*\.\d{2}|\d[\d,]*", rest)
        if match:
            try:
                found.append((label.strip(), Decimal(match.group(0).replace(",", ""))))
            except InvalidOperation:
                continue
    return found


def _recover_monthly_plan(current_value: str | None, text: str, warnings: list[str]) -> str | None:
    candidates: set[Decimal] = {amount for _label, amount in _labelled_plan_lines(text)}
    current = _try_money(current_value)
    if current is not None and current in _source_amount_values(text):
        return _money_str(current)
    if len(candidates) == 1:
        return _money_str(next(iter(candidates)))
    if len(candidates) > 1:
        warnings.append(
            "Multiple conflicting monthly plan amounts found in the document text; "
            "monthly plan charge left blank."
        )
        return None
    if current is not None:
        warnings.append(
            "Monthly plan charge in extraction was not found in the document text and was cleared."
        )
    return None


def _recover_provider_field(model: object, text: str, warnings: list[str]) -> None:
    provider = getattr(model, "provider", None)
    if provider and _provider_supported(provider, text):
        return
    recovered = _recover_provider(text)
    if recovered:
        if provider:
            warnings.append(
                "Provider in extraction was not supported by the document text; "
                "recovered from the document heading."
            )
        model.provider = recovered  # type: ignore[attr-defined]


def _recover_base_plan_label(model: ExtractedAgreement, text: str) -> None:
    """Recover the labelled plan-charge name when unambiguous (BI-024).

    Only sets ``base_plan_label`` when exactly one distinct amount is
    labelled as a plan charge and it equals the (possibly recovered)
    monthly plan charge. ``service_description`` is never overwritten.
    """
    if model.base_plan_label:
        return
    monthly = _try_money(model.monthly_plan_charge)
    if monthly is None:
        return
    matches = [
        label for label, amount in _labelled_plan_lines(text) if amount == monthly
    ]
    distinct_amounts = {amount for _label, amount in _labelled_plan_lines(text)}
    if len(distinct_amounts) == 1 and len(set(matches)) == 1:
        model.base_plan_label = matches[0]


def _recover_account_reference(model: object, text: str, warnings: list[str]) -> None:
    """Recover a missing/unsupported account reference from its labelled line.

    Applied per document from that document's own text only — identifiers
    are never copied between documents (BI-025).
    """
    candidates: list[str] = []
    for match in re.finditer(
        r"(?im)^\s*account(?:\s*(?:reference|no\.?|number|id))?\s*:\s*(.+?)\s*$", text
    ):
        value = match.group(1).strip().strip(",;")
        if value and value not in candidates:
            candidates.append(value)
    current = getattr(model, "account_reference", None)
    if current and current in candidates:
        return
    if len(candidates) == 1:
        if current:
            warnings.append(
                "Account reference in extraction was not supported by the document text; "
                "recovered from the labelled account field."
            )
        model.account_reference = candidates[0]  # type: ignore[attr-defined]
    elif len(candidates) > 1:
        warnings.append(
            "Multiple conflicting account references found in the document text; "
            "account reference left blank."
        )
        model.account_reference = None  # type: ignore[attr-defined]


def _recover_agreement(model: ExtractedAgreement, text: str) -> None:
    warnings = model.extraction_warnings
    _recover_provider_field(model, text, warnings)
    _recover_account_reference(model, text, warnings)
    _recover_tax(model, text, warnings)
    _recover_billing_period(model, text, warnings)
    model.monthly_plan_charge = _recover_monthly_plan(
        model.monthly_plan_charge, text, warnings
    )
    _recover_base_plan_label(model, text)
    _recover_agreement_charges(model, text)


def _is_identifier_rest(rest: str) -> bool:
    """Return True when *rest* text after a colon label is an identifier/code,
    not a monetary amount.  Detects patterns like SA-2025-0771, INV-2025-0917,
    NB-8842, ABC12345XYZ where alphabetic prefixes/suffixes surround
    numeric substrings embedded in the text.
    """
    # Strip currency glyphs that the normal path already handles,
    # then check for alphabetic characters around any numeric substring.
    cleaned = rest.replace("\u25a0", "").replace("\u20b9", "")
    # Find all numeric sequences in the cleaned rest text
    for m in re.finditer(r"\d[\d,]*\.\d{2}|\d[\d,]*", cleaned):
        start, end = m.start(), m.end()
        before = cleaned[:start]
        after = cleaned[end:]
        # If there are alphabetic characters before the number or after it,
        # the numeric substring is part of an identifier/code, not a monetary value.
        if re.search(r"[a-zA-Z]", before) or re.search(r"[a-zA-Z]", after):
            return True
    return False


def _labelled_money_lines(text: str) -> list[tuple[str, Decimal, str]]:
    """(label, amount, raw line) for every explicitly labelled money line."""
    found: list[tuple[str, Decimal, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if ":" not in line:
            continue
        label, rest = line.split(":", 1)
        # BI-031: skip labelled lines where the rest is an identifier/rest code,
        # not a monetary amount (e.g. SA-2025-0771, INV-2025-0917, NB-8842).
        if _is_identifier_rest(rest):
            continue
        match = re.search(r"\d[\d,]*\.\d{2}|\d[\d,]*", rest.replace("\u25a0", "").replace("\u20b9", ""))
        if not match:
            continue
        try:
            amount = Decimal(match.group(0).replace(",", ""))
        except InvalidOperation:
            continue
        found.append((label.strip(), amount, line))
    return found


def _is_total_label(label: str) -> bool:
    lowered = label.lower()
    return "total payable" in lowered or lowered == "total" or "amount payable" in lowered


def _is_subtotal_label(label: str) -> bool:
    return "subtotal" in label.lower()


def _is_tax_label(label: str) -> bool:
    lowered = label.lower()
    return ("gst" in lowered or "tax" in lowered) and not _is_total_label(label)


def _is_discount_label(label: str) -> bool:
    lowered = label.lower()
    return "discount" in lowered or "credit" in lowered


def _classify_charge_kind(label: str) -> str:
    lowered = label.lower()
    if "plan" in lowered:
        return "plan"
    if "add-on" in lowered or "addon" in lowered or "add on" in lowered:
        return "addon"
    if "discount" in lowered:
        return "discount"
    if "credit" in lowered:
        return "credit"
    if "gst" in lowered or "tax" in lowered:
        return "tax"
    if "additional" in lowered or "service" in lowered:
        return "service"
    return "other"


def _recover_scalar(
    current: str | None,
    candidates: set[Decimal],
    source_amounts: set[Decimal],
    field: str,
    warnings: list[str],
) -> str | None:
    """Keep a supported model value; else recover a unique candidate from text.

    When *source_amounts* is empty no recovery is possible from the document
    text, so the model value is preserved rather than cleared — it was
    extracted by a previous step (LLM or earlier pipeline stage).
    """
    current_amount = _try_money(current)
    if current_amount is not None and current_amount in source_amounts:
        return _money_str(current_amount)
    if not source_amounts:
        # No source amounts available for recovery; preserve the model value.
        if current_amount is not None:
            warnings.append(
                f"{field} in extraction was not verified against document text; "
                "preserved from extraction."
            )
        return _money_str(current_amount) if current_amount is not None else None
    if len(candidates) == 1:
        return _money_str(next(iter(candidates)))
    if len(candidates) > 1:
        warnings.append(
            f"Multiple conflicting {field} amounts found in the document text; left blank."
        )
        return None
    if current_amount is not None:
        warnings.append(
            f"{field} in extraction was not found in the document text and was cleared."
        )
    return None


def _reconcile_line_items(
    model_lines: list[BillCharge],
    source_lines: list[tuple[str, Decimal, str]],
    warnings: list[str],
) -> list[BillCharge]:
    """Merge model line items with labelled source lines, one-to-one.

    Matched pairs keep the model's classification but take the source
    amount; unmatched source lines (including genuine duplicates) are
    appended; unsupported invented model lines are dropped with a warning.

    When *source_lines* is empty the model's line items are preserved
    unchanged — no source text means no reason to discard extracted charges.
    """
    if not source_lines and not model_lines:
        return []
    if not source_lines:
        warnings.append(
            "No charge lines recovered from invoice text; model line items preserved."
        )
        return list(model_lines)
    source_amounts = {amount for _label, amount, _raw in source_lines}
    used: set[int] = set()
    result: list[BillCharge] = []
    for model_line in model_lines:
        match_index = next(
            (
                i
                for i, (src_label, _amt, _raw) in enumerate(source_lines)
                if i not in used and _labels_equivalent(model_line.label, src_label)
            ),
            None,
        )
        model_amount = _charge_amount(model_line)
        if match_index is not None:
            used.add(match_index)
            _src_label, src_amount, raw_line = source_lines[match_index]
            result.append(
                BillCharge(
                    kind=model_line.kind,
                    label=model_line.label,
                    amount=_money_str(src_amount),
                    quantity=model_line.quantity,
                    source_excerpt=model_line.source_excerpt or raw_line[:300],
                )
            )
        elif model_amount is not None and model_amount in source_amounts:
            result.append(model_line)
        else:
            warnings.append(
                f"Unsupported line item '{model_line.label}' was removed during reconciliation."
            )
    for i, (src_label, src_amount, raw_line) in enumerate(source_lines):
        if i not in used:
            result.append(
                BillCharge(
                    kind=_classify_charge_kind(src_label),  # type: ignore[arg-type]
                    label=src_label,
                    amount=_money_str(src_amount),
                    source_excerpt=raw_line[:300],
                )
            )
    return result


def _is_charge_label(label: str) -> bool:
    """Return True when *label* represents an actual invoice charge line.

    Excludes dates, account references, billing periods, customer details,
    tax percentages, subtotals, totals, discounts, and document metadata.
    Supports case/spacing/abbreviation variations for identifier patterns.
    """
    lowered = label.lower()
    if lowered.startswith(("customer", "account", "date", "billing", "provider")):
        return False
    if "payable" in lowered:
        return False
    if _is_total_label(label):
        return False
    if _is_subtotal_label(label):
        return False
    if _is_tax_label(label):
        return False
    if _is_discount_label(label):
        return False
    # BI-029/BI-030: exclude identifier and metadata labels
    # Agreement/invoice IDs, numbers, reference codes, and similar patterns
    metadata_prefixes = (
        "agreement", "invoice", "reference", "number", "id",
        "gstin", "pan", "hsn", "sac", "phone", "pin",
        "order", "transaction", "customer", "service", "document",
    )
    # Check if label starts with a metadata prefix or contains
    # metadata keywords that indicate it's not a charge
    for prefix in metadata_prefixes:
        if lowered.startswith(prefix) or lowered == prefix:
            return False
    # Check for common identifier patterns: alphanumeric codes
    # with hyphens/prefixes like SA-2025-0771, INV-2025-0917, NB-8842
    # These contain alpha chars mixed with numbers and separators
    # but the _is_charge_label exclusion above handles most cases.
    # Additional structural validation in BI-031 will handle edge cases.
    return True


def _recover_invoice_financials(model: ExtractedInvoice, text: str) -> None:
    """Deterministic recovery of invoice lines/totals from labelled lines (BI-026)."""
    warnings = model.extraction_warnings
    labelled = _labelled_money_lines(text)
    source_amounts: set[Decimal] = {amount for _l, amount, _r in labelled} | _source_amount_values(text)
    charge_lines = [
        (label, amount, raw)
        for label, amount, raw in labelled
        if _is_charge_label(label)
        and not _is_total_label(label)
        and not _is_subtotal_label(label)
        and not _is_tax_label(label)
        and not _is_discount_label(label)
    ]
    model.line_items = _reconcile_line_items(model.line_items, charge_lines, warnings)

    subtotal_candidates = {a for l, a, _r in labelled if _is_subtotal_label(l)}
    model.subtotal = _recover_scalar(
        model.subtotal, subtotal_candidates, source_amounts, "subtotal", warnings
    )
    total_candidates = {a for l, a, _r in labelled if _is_total_label(l)}
    model.total_payable = _recover_scalar(
        model.total_payable, total_candidates, source_amounts, "total payable", warnings
    )
    tax_lines = [(l, a) for l, a, _r in labelled if _is_tax_label(l)]
    if len(tax_lines) == 1:
        tax_candidates = {tax_lines[0][1]}
    elif len(tax_lines) > 1 and all(
        re.match(r"(?i)(c|s)?gst", l.strip()) for l, _a in tax_lines
    ):
        tax_candidates = {sum((a for _l, a in tax_lines), Decimal("0"))}
    else:
        tax_candidates = {a for _l, a in tax_lines}
    model.tax_amount = _recover_scalar(
        model.tax_amount, tax_candidates, source_amounts, "tax amount", warnings
    )
    discount_lines = [a for l, a, _r in labelled if _is_discount_label(l)]
    if discount_lines:
        discount_candidates = {sum(discount_lines, Decimal("0"))}
        model.discount_total = _recover_scalar(
            model.discount_total, discount_candidates, source_amounts, "discount total", warnings
        )


def _recover_agreement_charges(model: ExtractedAgreement, text: str) -> None:
    """Fill empty agreed-charge/discount lists from labelled agreement lines."""
    warnings = model.extraction_warnings
    labelled = _labelled_money_lines(text)
    monthly = _try_money(model.monthly_plan_charge)
    if not model.agreed_charges:
        charges: list[BillCharge] = []
        for label, amount, raw in labelled:
            lowered = label.lower()
            if (
                "payable" in lowered
                or _is_tax_label(label)
                or _is_discount_label(label)
                or lowered.startswith(
                    ("customer", "account", "service", "billing", "provider", "date", "agreement")
                )
            ):
                continue
            if monthly is not None and amount == monthly and "plan" in lowered:
                continue  # base plan represented via monthly_plan_charge
            charges.append(
                BillCharge(
                    kind=_classify_charge_kind(label),  # type: ignore[arg-type]
                    label=label,
                    amount=_money_str(amount),
                    source_excerpt=raw[:300],
                )
            )
        model.agreed_charges = charges
    if not model.discounts:
        model.discounts = [
            BillCharge(
                kind="discount",
                label=label,
                amount=_money_str(amount),
                source_excerpt=raw[:300],
            )
            for label, amount, raw in labelled
            if _is_discount_label(label)
        ]


def _recover_invoice(model: ExtractedInvoice, text: str) -> None:
    warnings = model.extraction_warnings
    _recover_provider_field(model, text, warnings)
    _recover_account_reference(model, text, warnings)
    _recover_tax(model, text, warnings)
    _recover_billing_period(model, text, warnings)
    _recover_invoice_financials(model, text)


# ---------------------------------------------------------------------------
# Workflow service (session caches only; mirrors OfferAnalysisService)
# ---------------------------------------------------------------------------


class BillAnalysisService:
    def __init__(self, gateway: SarvamGateway, settings: Settings) -> None:
        self._gateway = gateway
        self._settings = settings
        self._results_by_submission: dict[str, BillAnalysisResponse] = {}
        self._inflight: set[str] = set()
        self._job_by_hash: dict[str, str] = {}
        self._extracted_by_hash: dict[str, tuple[dict, dict | None]] = {}

    def _extract_doc(
        self,
        data: bytes,
        filename: str,
        *,
        resume_job_id: str | None,
        fields: list[str],
        mapper: object,
        label: str,
        doc_kind: str,
    ) -> tuple[dict, dict | None]:
        digest = hashlib.sha256(data).hexdigest()
        # Versioned extraction cache: entries produced by the pre-fix
        # pipeline (plain digest keys) are never reused (BI-019..BI-022).
        # The Document AI job cache above remains keyed by content hash, so
        # completed jobs are still resumable without resubmission.
        extracted_key = f"extraction-v4:{digest}"
        cached = self._extracted_by_hash.get(extracted_key)
        if cached is not None:
            logger.info("bill docai reused from session cache filename=%s", filename)
            return cached
        job_id = resume_job_id or self._job_by_hash.get(digest)
        if not job_id:
            job = self._gateway.submit_parse_document(data, filename, output_format="json")
            job_id = job.job_id
            self._job_by_hash[digest] = job_id
        results = self._gateway.poll_document(job_id)
        text = _text_from_results(results)
        if not text.strip():
            raise SarvamError.invalid_response()
        extraction = self._gateway.extract_financial_fields(
            FinancialExtractionRequest(
                text=text,
                fields=fields,
                instruction=f"{label}. {_CHARGE_INSTRUCTION}",
            )
        )
        mapped = mapper(extraction.values)  # type: ignore[operator]
        # Deterministic source-grounded recovery for explicitly labelled
        # fields the model missed or misread (evidence text itself unchanged).
        if doc_kind == "agreement":
            _recover_agreement(mapped, text)
        else:
            _recover_invoice(mapped, text)
        dumped = mapped.model_dump(mode="json") if hasattr(mapped, "model_dump") else dict(mapped)  # type: ignore[arg-type]
        self._extracted_by_hash[extracted_key] = (dumped, results)
        return dumped, results

    def analyze(
        self,
        agreement_file: tuple[str, bytes],
        invoice_file: tuple[str, bytes],
        *,
        submission_id: str | None = None,
        job_a: str | None = None,
        job_b: str | None = None,
    ) -> BillAnalysisResponse:
        if submission_id:
            completed = self._results_by_submission.get(submission_id)
            if completed is not None:
                return completed
            if submission_id in self._inflight:
                raise ApiError(
                    409,
                    "duplicate_submission",
                    "This analysis is already in progress. Please wait for it to finish.",
                )
            self._inflight.add(submission_id)
        try:
            validate_upload(agreement_file[0], agreement_file[1], self._settings, "agreement_file")
            validate_upload(invoice_file[0], invoice_file[1], self._settings, "invoice_file")
            agreement_raw, agreement_evidence = self._extract_doc(
                agreement_file[1], agreement_file[0], resume_job_id=job_a,
                fields=_AGREEMENT_FIELDS, mapper=_agreement_from_values,
                label=(
                    "Extract agreement terms. Provider exactly as headed at top. "
                    "monthly_plan_charge is pre-tax price only, never payable total. "
                    "tax_rate_pct = stated GST %. Copy billing_period exactly."
                ),
                doc_kind="agreement",
            )
            invoice_raw, invoice_evidence = self._extract_doc(
                invoice_file[1], invoice_file[0], resume_job_id=job_b,
                fields=_INVOICE_FIELDS, mapper=_invoice_from_values,
                label=(
                    "Extract invoice fields. Provider exactly as headed at top. "
                    "tax_rate_pct = stated GST %. Copy billing_period exactly."
                ),
                doc_kind="invoice",
            )
            response = build_response(
                ExtractedAgreement.model_validate(agreement_raw),
                agreement_evidence,
                ExtractedInvoice.model_validate(invoice_raw),
                invoice_evidence,
            )
            if submission_id:
                self._results_by_submission[submission_id] = response
            return response
        finally:
            if submission_id:
                self._inflight.discard(submission_id)

    def recalculate(
        self,
        agreement: ExtractedAgreement,
        invoice: ExtractedInvoice,
        source_evidence_a: dict | None = None,
        source_evidence_b: dict | None = None,
    ) -> BillAnalysisResponse:
        """Deterministic recomputation only — no Document AI, no LLM calls."""
        return build_response(
            agreement,
            source_evidence_a,
            invoice,
            source_evidence_b,
            based_on_user_corrections=True,
        )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

router = APIRouter(prefix="/api/bills", tags=["bills"])


def get_bill_service(request: Request) -> BillAnalysisService:
    return request.app.state.bill_service  # type: ignore[no-any-return]


@router.post("/analyze", response_model=BillAnalysisResponse)
def analyze_bill(
    request: Request,
    agreement_file: UploadFile = File(...),
    invoice_file: UploadFile = File(...),
    submission_id: str | None = Form(default=None),
    job_a: str | None = Form(default=None),
    job_b: str | None = Form(default=None),
    service: BillAnalysisService = Depends(get_bill_service),
) -> BillAnalysisResponse:
    result = service.analyze(
        (agreement_file.filename or "agreement.pdf", agreement_file.file.read()),
        (invoice_file.filename or "invoice.pdf", invoice_file.file.read()),
        submission_id=submission_id or None,
        job_a=job_a or None,
        job_b=job_b or None,
    )
    handle = request.app.state.explanations.publish("bills", bill_source(result))
    return result.model_copy(update={"explanation_id": handle})


@router.post("/recalculate", response_model=BillAnalysisResponse)
def recalculate_bill(
    request: Request,
    payload: BillRecalculateRequest,
    service: BillAnalysisService = Depends(get_bill_service),
) -> BillAnalysisResponse:
    result = service.recalculate(
        payload.agreement,
        payload.invoice,
        source_evidence_a=payload.source_evidence_a,
        source_evidence_b=payload.source_evidence_b,
    )
    handle = request.app.state.explanations.publish("bills", bill_source(result), payload.explanation_id)
    return result.model_copy(update={"explanation_id": handle})
