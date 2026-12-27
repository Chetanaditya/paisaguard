"""Deterministic opportunities derived from a verified subscription summary."""
from collections import Counter
from datetime import timedelta
from decimal import Decimal
from hashlib import sha256

from ..money import format_inr, round_money
from .insights import Alternative, Evidence, Recommendation, RecommendationResult
from .planner import plan
from .preferences import Preferences
from .recurrence import detect
from .schemas import SubscriptionSummary
from .simulation import annual_total, simulate

# Only specific services with a known shared function qualify.
FUNCTIONS = {
    "video streaming": {"entertainment:netflix", "entertainment:amazon prime"},
    "music streaming": {"music:spotify", "other:apple music subscription",
                        "other:youtube music subscription"},
    "cloud storage": {"cloud:google one", "cloud:icloud"},
    "graphic design": {"software:canva pro", "other:adobe express subscription"},
}
PRIORITY = {"high": 0, "medium": 1, "low": 2}


def _name(record):
    key = record.merchant.key
    return {"icloud": "iCloud", "gym membership": "gym membership"}.get(key, key.title())


def _item(category, records, rows, *, event="", **details):
    ids = tuple(r.subscription_id for r in records)
    identity = repr((category, ids, event)).encode()
    return Recommendation(
        recommendation_id=category + "-" + sha256(identity).hexdigest()[:24],
        category=category, subscription_ids=ids,
        evidence=tuple(Evidence.from_row(t) for t in rows), **details,
    )


def _changes(summary, by_merchant):
    for change in summary.findings.observed_changes:
        if change.current <= change.previous:
            continue
        record = by_merchant[change.merchant]
        name = _name(record)
        percent = f" by {change.percentage}%" if change.percentage is not None else ""
        latest = change.sources[-1] == record.observations[-1]
        title = f"Your {name} payment increased{percent}"
        if latest:
            explanation = (
                f"Your latest payment is {format_inr(change.difference)} higher than your "
                f"previous payment. If this continues, you could spend an additional "
                f"{format_inr(change.projected_annual_impact)} annually."
            )
        else:
            explanation = (f"On {change.observed_date}, the payment rose from "
                           f"{format_inr(change.previous)} to {format_inr(change.current)}.")
        yield _item(
            "price_increase", [record], change.sources, event=change.observed_date.isoformat(),
            title=title, explanation=explanation, priority="high" if latest else "low",
            recommended_action="Review your current plan and check whether a lower-cost option meets your needs.",
            basis="observed_fact", confidence="observed",
        )


def _duplicates(summary, by_merchant):
    occurrences = Counter()
    for finding in summary.findings.possible_duplicates:
        record = by_merchant[finding.merchant]
        a, b = finding.original, finding.extra
        identity = (record.subscription_id, b.date, b.amount, b.transaction_id, b.reference)
        occurrences[identity] += 1
        yield _item(
            "possible_duplicate", [record], [a, b], event=(identity, occurrences[identity]),
            title=f"Check two similar payments to {_name(record)}",
            explanation=(f"You paid {format_inr(a.amount)} on {a.date} and "
                         f"{format_inr(b.amount)} on {b.date}. Both could be valid."),
            recommended_action="Check both receipts and contact the merchant if one charge looks incorrect.",
            priority="high", basis="estimated_opportunity", confidence="possible",
            potential_one_time_recovery=b.amount, requires_confirmation=True,
        )


def _overlaps(eligible, protected):
    for function, members in FUNCTIONS.items():
        group = [eligible[key] for key in sorted(members & eligible.keys())]
        if len(group) < 2:
            continue
        # Require overlapping observed histories, not just similar historical charges.
        if max(r.observations[0].date for r in group) > min(r.observations[-1].date for r in group):
            continue
        annual = annual_total(group)
        monthly = round_money(annual / 12)
        names = " and ".join(_name(r) for r in group)
        note = (" Amazon Prime may include other benefits." if "entertainment:amazon prime" in members
                else "")
        alternatives = []
        for record in group:
            if record.subscription_id in protected:
                continue
            savings = simulate(group, [record.subscription_id])
            alternatives.append(Alternative(
                discontinue_id=record.subscription_id,
                keep_ids=tuple(r.subscription_id for r in group if r != record),
                potential_monthly_savings=savings.potential_monthly_savings,
                potential_annual_savings=savings.potential_annual_savings,
            ))
        yield _item(
            "overlap", group, [r.observations[-1] for r in group], event=function,
            title=f"Compare your {function} services",
            explanation=(f"{names} cost an estimated {format_inr(monthly)} per month together."
                         f"{note} Shared features alone do not make either service redundant."),
            recommended_action="Compare the benefits you use. Consider each alternative separately.",
            priority="medium", confidence="possible", basis="estimated_opportunity",
            combined_monthly=monthly, combined_annual=annual, alternatives=alternatives,
            requires_confirmation=bool(alternatives),
        )


def _missing(record, periods, reference):
    if (record.confidence != "possible" or len(record.observations) < 3
            or record.merchant.category in ("non_subscription", "uncertain")):
        return None
    rows = record.observations
    _, strength, estimate = detect(list(rows), periods, rows[-1].date, 3)
    if strength != "strong" or not estimate:
        return None
    due = estimate.estimated_date
    through = due + timedelta(days=3)
    if through > reference:
        return None
    cursor = rows[0].date
    for period in sorted(periods, key=lambda s: s.start):
        if period.start > cursor:
            break
        if period.end >= through:
            return due
        if period.end >= cursor:
            cursor = period.end + timedelta(days=1)
    return None


def _individual(summary, eligible, prefs, threshold, window):
    for key, record in eligible.items():
        row = record.observations[-1]
        name = _name(record)
        if key in prefs.rarely_used_ids and record.annual_projection:
            savings = simulate([record], [key])
            yield _item(
                "rarely_used", [record], [row], title=f"Review whether to keep {name}",
                explanation=(f"You marked {name} as rarely used. Discontinuing it could save "
                             f"{format_inr(savings.potential_monthly_savings)} per month."),
                recommended_action="Check the terms and confirm whether you want to discontinue it.",
                priority="high", confidence="user_confirmed", basis="user_preference",
                potential_monthly_savings=savings.potential_monthly_savings,
                potential_annual_savings=savings.potential_annual_savings,
                requires_confirmation=True, eligible_for_plan=True,
            )
        if summary.projected_annual and record.annual_projection * 100 >= threshold * summary.projected_annual:
            share = round_money(record.annual_projection * 100 / summary.projected_annual)
            yield _item(
                "high_cost", [record], [row],
                title=f"Your {name} accounts for approximately {share}% of your subscription spending.",
                explanation=f"Its estimated monthly cost is {format_inr(record.normalized_monthly_estimate)}.",
                recommended_action=("Check whether your membership cost reflects how frequently you use it."
                                    if record.merchant.category == "fitness"
                                    else "Check whether the benefits you use justify this cost."),
                priority="medium", confidence="estimated", basis="information",
                spending_share_percent=share,
            )
        if record.renewal:
            due = record.renewal.estimated_date
            days = (due - summary.reference_date).days
            if 0 < days <= window:
                yield _item(
                    "upcoming_renewal", [record], [row], event=due.isoformat(),
                    title=f"{name[0].upper() + name[1:]} may renew on {due}",
                    explanation=f"Based on your recent payments, the estimated amount is {format_inr(row.amount)}.",
                    recommended_action="Check the renewal date and amount with the provider.",
                    priority="medium" if days <= 7 else "low", confidence="estimated",
                    basis="information", estimated_renewal=due, projected_payment=row.amount,
                )


def recommend(summary: SubscriptionSummary, periods=(), preferences: Preferences | None = None,
              *, threshold=Decimal(30), window=30) -> RecommendationResult:
    prefs = preferences or Preferences()
    protected = prefs.protected
    eligible = {r.subscription_id: r for r in summary.candidates if r.eligible}
    if (protected | set(prefs.rarely_used_ids)) - eligible.keys():
        raise ValueError("Use only eligible subscription identifiers from this analysis.")
    by_merchant = {r.merchant: r for r in summary.candidates}
    items = [
        *_changes(summary, by_merchant),
        *_duplicates(summary, by_merchant),
        *_overlaps(eligible, protected),
        *_individual(summary, eligible, prefs, threshold, window),
    ]
    if not summary.findings.missing_amounts:
        for record in summary.candidates:
            due = _missing(record, periods, summary.reference_date)
            if due:
                items.append(_item(
                    "payment_missing", [record], [record.observations[-1]], event=due.isoformat(),
                    title="Payment no longer observed.",
                    explanation=(f"The expected {_name(record)} payment around {due} was absent "
                                 "from the covered statements. Its status is unknown."),
                    recommended_action="Check the provider's records to confirm your current plan.",
                    priority="low", confidence="possible", basis="information",
                ))

    dismissed = set(prefs.dismissed_recommendation_ids)
    if dismissed - {item.recommendation_id for item in items}:
        raise ValueError("Unknown recommendation identifier for this review.")
    savings_plan = plan(summary, prefs)
    selected = set(savings_plan.selected_ids) if savings_plan else set()

    def rank(item):
        ids = item.subscription_ids
        impact = sum(eligible[k].annual_projection for k in ids if k in eligible)
        return (
            not (item.eligible_for_plan and selected.intersection(ids)),
            item.basis != "user_preference",
            item.category != "upcoming_renewal" and all(k in protected for k in ids),
            PRIORITY[item.priority], item.confidence == "possible",
            item.estimated_renewal or summary.reference_date,
            -(item.potential_one_time_recovery or impact), item.recommendation_id,
        )

    reviews, one_time, alerts = [], [], []
    for item in sorted(items, key=rank):
        if item.recommendation_id in dismissed:
            continue
        if item.category == "possible_duplicate":
            one_time.append(item)
        elif item.category in ("upcoming_renewal", "payment_missing"):
            alerts.append(item)
        else:
            reviews.append(item)
    warnings = []
    if summary.uncertain_count:
        warnings.append("Uncertain recurring payments are excluded from estimated savings.")
    if one_time:
        warnings.append("Any recovery depends on verification. It is separate from recurring savings.")
    if savings_plan and savings_plan.search_limited:
        warnings.append("A different combination may come closer to your target.")
    return RecommendationResult(
        existing_monthly=summary.normalized_monthly, existing_annual=summary.projected_annual,
        recommendations=reviews, one_time_opportunities=one_time, alerts=alerts,
        plan=savings_plan, warnings=warnings,
    )
