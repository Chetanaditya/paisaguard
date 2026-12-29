"""Allowlisted explanation text derived from completed backend calculations."""
from dataclasses import dataclass
from decimal import Decimal
import re
from typing import TYPE_CHECKING
from unicodedata import category

from .errors import SarvamError
from .subscriptions.merchants import ALIASES

if TYPE_CHECKING:
    from .bills import BillAnalysisResponse
    from .offers import OfferAnalysisResponse
    from .subscriptions.models import Review

MAX_EXPLANATION_CHARS = 1000
_SLOT = re.compile(r"\[PG\d+\]")
_SCRIPT = {"hi-IN": re.compile("[\u0900-\u097f]"), "te-IN": re.compile("[\u0c00-\u0c7f]")}


@dataclass(frozen=True)
class Source:
    template: str
    values: tuple[str, ...]
    hindi_template: str | None = None

    def restore(self, text: str) -> str:
        return _SLOT.sub(lambda match: self.values[int(match[0][3:-1])], text)

    def local_text(self, language: str) -> str | None:
        if language == "hi-IN" and self.hindi_template is not None:
            # Apply the same slot checks to the local template before restoring any facts.
            return self.translated(self.hindi_template, language)
        if language == "en-IN":
            text = self.restore(self.template)
            if len(text) > MAX_EXPLANATION_CHARS:
                raise SarvamError.invalid_response()
            return text
        return None

    def translated(self, text: str, language: str) -> str:
        if not isinstance(text, str) or not text.strip():
            raise SarvamError.invalid_response(reason="empty_translation")
        if len(text) > MAX_EXPLANATION_CHARS:
            raise SarvamError.invalid_response(reason="translation_too_long")
        expected = [f"[PG{i}]" for i in range(len(self.values))]
        markers = _SLOT.findall(text)
        if markers != expected:
            if len(markers) < len(expected):
                reason = "placeholder_missing_or_malformed"
            elif len(markers) > len(expected):
                reason = "extra_placeholder"
            elif sorted(markers) == sorted(expected):
                reason = "placeholder_order"
            elif [int(marker[3:-1]) for marker in markers] == list(range(len(expected))):
                # Diagnostic only. Also catches noncanonical zero padding.
                reason = "placeholder_digit_format"
            else:
                reason = "placeholder_identity"
            raise SarvamError.invalid_response(reason=reason)
        prose = _SLOT.sub("", text)
        if (re.search(r"\bPG\b", prose, re.IGNORECASE)
                or any(char.isnumeric() or category(char) == "Sc" or char in "%٪％[]" for char in prose)):
            raise SarvamError.invalid_response(reason="unexpected_token_outside_placeholder")
        if not _SCRIPT[language].search(prose):
            raise SarvamError.invalid_response(reason="missing_target_script")
        restored = self.restore(text).strip()
        if len(restored) > MAX_EXPLANATION_CHARS:
            raise SarvamError.invalid_response(reason="restored_translation_too_long")
        return restored


def source(sentences: list[tuple[str, tuple[str, ...]]]) -> Source:
    values: list[str] = []
    lines = []
    for sentence, facts in sentences:
        markers = [f"[PG{i}]" for i in range(len(values), len(values) + len(facts))]
        lines.append(sentence.format(*markers))
        values.extend(facts)
    return Source(" ".join(lines), tuple(values))


def inr(amount: str | Decimal) -> str:
    return f"₹{amount}"


def offer_source(result: "OfferAnalysisResponse") -> Source:
    comparison = result.comparison
    lines = []
    if comparison.comparable and comparison.total_difference is not None:
        for label, offer in (("Offer A", result.offer_a), ("Offer B", result.offer_b)):
            if offer.calculation.total_payable is not None:
                lines.append((f"The calculated total for {label} is {{}}.",
                              (inr(offer.calculation.total_payable),)))
        if comparison.cheaper_offer:
            lines.append((f"Offer {comparison.cheaper_offer} would cost {{}} less based on these terms.",
                          (inr(comparison.total_difference),)))
        else:
            lines.append(("Both offers have the same calculated total.", ()))
        installments_a = result.offer_a.calculation.installments
        installments_b = result.offer_b.calculation.installments
        if installments_a and installments_b and installments_a != installments_b:
            lines.append(("The offers have different repayment periods.", ()))
    else:
        lines.append(("The available terms do not support a reliable total-cost comparison.", ()))
    if result.conditional_savings:
        lines.append(("Any lower total from removing an optional charge depends on the provider agreeing to remove it.", ()))
    if result.based_on_user_corrections:
        lines.append(("This comparison includes values you corrected.", ()))
    return source(lines)


def bill_source(result: "BillAnalysisResponse") -> Source:
    summary = result.summary
    lines = []
    if summary.actual_billed_amount is not None:
        lines.append(("The billed total used in this review is {}.", (inr(summary.actual_billed_amount),)))
    if summary.tax_rate_pct is not None:
        lines.append(("The invoice check uses a GST rate of {}.", (f"{summary.tax_rate_pct}%",)))
    if summary.comparable and summary.expected_payable_amount is not None:
        lines.append(("The expected total under the reviewed terms is {}.", (inr(summary.expected_payable_amount),)))
        amount = summary.potentially_disputed_amount
        if amount is not None and Decimal(amount) > 0:
            lines.append(("The amount you may be able to dispute is {}. Any refund or adjustment is unconfirmed.",
                          (inr(amount),)))
        elif amount is not None:
            lines.append(("The review did not identify a positive net amount to dispute.", ()))
    else:
        lines.append(("The available details do not support a reliable comparison with the agreement.", ()))
    amount = summary.confirmed_arithmetic_overcharge
    if Decimal(amount) > 0:
        lines.append(("The invoice arithmetic shows an overcharge of {}.", (inr(amount),)))
        if summary.comparable and summary.potentially_disputed_amount is not None:
            lines.append(("The net disputed amount already accounts for invoice arithmetic errors.", ()))
    if result.based_on_user_corrections:
        lines.append(("This review includes values you corrected.", ()))
    return source(lines)


def subscription_source(review: "Review") -> Source:
    analysis = review.analysis
    assert review.complete and analysis is not None
    lines = [
        ("The total observed for identified subscriptions is {}.",
         "पहचानी गई सदस्यताओं के लिए दर्ज कुल भुगतान {} है।", (inr(analysis.total_observed),)),
        ("The estimated monthly cost of identified subscriptions is {}.",
         "पहचानी गई सदस्यताओं की अनुमानित मासिक लागत {} है।", (inr(analysis.normalized_monthly),)),
    ]
    change = next((item for item in reversed(analysis.findings.observed_changes)
                   if item.current > item.previous and item.merchant.key in ALIASES), None)
    if change:
        # Canonical catalogue names keep arbitrary statement descriptions and
        # user-edited merchant strings out of the explanation and speech input.
        name = "iCloud" if change.merchant.key == "icloud" else change.merchant.key.title()
        lines.append(("A payment increase was observed for {}.",
                      "{} के भुगतान में बढ़ोतरी देखी गई।", (f"{name} ({change.observed_date.isoformat()})",)))
        if change.percentage is not None:
            lines.append(("The observed payment increased by {}.",
                          "दर्ज भुगतान में {} की बढ़ोतरी हुई।", (f"{change.percentage}%",)))
    if review.recommendations:
        alternative = next((option for item in review.recommendations.recommendations
                            for option in item.alternatives if option.potential_monthly_savings > 0), None)
        if alternative:
            lines.append(("One overlap scenario estimates a monthly reduction of {} if billing stops for the service in that scenario.",
                          "मिलती-जुलती सदस्यताओं के एक परिदृश्य में, संबंधित सेवा की बिलिंग बंद होने पर मासिक खर्च में {} की अनुमानित कमी हो सकती है।",
                          (inr(alternative.potential_monthly_savings),)))
    lines.extend([
        ("Recurring savings are only possible if future charges actually stop or decrease.",
         "नियमित बचत तभी संभव है, जब आगे के शुल्क वास्तव में बंद हों या घटें।", ()),
        ("Cancellation statuses are self-reported. Actual cancellations and savings remain unverified.",
         "सदस्यता रद्द करने की स्थिति उपयोगकर्ता खुद बताते हैं। वास्तविक रद्दीकरण और बचत अभी सत्यापित नहीं हैं।", ()),
    ])
    # Both languages use the same facts and sentence order. Hindi uses fixed
    # prose so translation cannot alter the slots before restoration.
    english = source([(line, facts) for line, _, facts in lines])
    hindi = source([(line, facts) for _, line, facts in lines])
    return Source(english.template, english.values, hindi.template)
