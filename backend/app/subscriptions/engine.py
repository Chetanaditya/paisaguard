from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from itertools import pairwise

from ..money import round_money
from .merchants import REVERSAL, identify
from .recurrence import INTERVALS, detect
from .schemas import (
    Findings, Merchant, PotentialDuplicate, PriceChange, Statement,
    SubscriptionCandidate, SubscriptionSummary, Transaction,
)
from .simulation import annual_total


def _unique(periods, reference):
    """Prefer bank IDs. Preserve multiplicity of anonymous rows within a statement."""
    seen = set()
    for statement in periods:
        counts = defaultdict(int)
        for t in statement.transactions:
            if t.date > reference or t.direction != "debit":
                continue
            if REVERSAL.search(t.narration + " " + t.merchant):
                continue
            if t.transaction_id:
                identity = ("id", t.transaction_id)
            elif t.reference:
                identity = ("reference", t.reference, t.date, t.amount, identify(t).key)
            else:
                fingerprint = (t.date, t.narration, t.merchant, t.amount)
                counts[fingerprint] += 1
                identity = (*fingerprint, counts[fingerprint])
            if identity not in seen:
                seen.add(identity)
                yield t


def _candidate(merchant: Merchant, rows: list[Transaction], periods, reference, tolerance):
    frequency, confidence, renewal = detect(rows, periods, reference, tolerance)
    annual = None
    if confidence == "strong" and merchant.category not in ("non_subscription", "uncertain"):
        annual = rows[-1].amount * (12 // INTERVALS[frequency])
    return SubscriptionCandidate(
        merchant=merchant, subscription_id=f"{merchant.category}:{merchant.key}",
        observations=rows, frequency=frequency, confidence=confidence, renewal=renewal,
        annual_projection=annual,
        normalized_monthly_estimate=round_money(annual / 12) if annual is not None else None,
    )


def _changes(candidate):
    for before, after in pairwise(candidate.observations):
        delta = after.amount - before.amount
        if delta:
            yield PriceChange(
                merchant=candidate.merchant, previous=before.amount, current=after.amount,
                difference=abs(delta), observed_date=after.date, sources=(before, after),
                percentage=round_money(delta * 100 / before.amount) if before.amount else None,
                projected_annual_impact=delta * (12 // INTERVALS[candidate.frequency]),
            )


def analyze(statements: Iterable[Statement], reference_date: date | None = None,
            *, tolerance_days: int = 3) -> SubscriptionSummary:
    periods = tuple(statements)
    reference = reference_date or max(s.end for s in periods)
    groups = defaultdict(list)
    missing, duplicates = [], []
    last = {}
    for t in sorted(_unique(periods, reference), key=lambda row: row.date):
        if t.amount is None:
            missing.append(t)
            continue
        merchant = identify(t)
        key = (merchant, t.amount)
        prior = last.get(key)
        if prior and (t.date - prior.date).days <= 1:
            duplicates.append(PotentialDuplicate(merchant=merchant, original=prior, extra=t))
            continue
        last[key] = t
        groups[merchant].append(t)

    records = [_candidate(m, rows, periods, reference, tolerance_days)
               for m, rows in groups.items()]
    likely = [r for r in records if r.eligible]
    annual = annual_total(likely)
    changes = [change for r in likely for change in _changes(r)]
    observed = defaultdict(Decimal)
    for r in likely:
        for t in r.observations:
            observed[t.date.strftime("%Y-%m")] += t.amount
    return SubscriptionSummary(
        reference_date=reference, candidates=records, likely_count=len(likely),
        excluded_ids=[r.subscription_id for r in records if not r.eligible],
        uncertain_count=sum(
            r.confidence != "insufficient" and not r.eligible
            and r.merchant.category != "non_subscription" for r in records
        ),
        projected_annual=annual, normalized_monthly=round_money(annual / 12),
        observed_by_month=dict(sorted(observed.items())),
        total_observed=sum(observed.values(), Decimal(0)),
        observed_increases=sum(c.current > c.previous for c in changes),
        projected_annual_change=sum((c.projected_annual_impact for c in changes), Decimal(0)),
        findings=Findings(possible_duplicates=duplicates, observed_changes=changes,
                          missing_amounts=missing),
    )
