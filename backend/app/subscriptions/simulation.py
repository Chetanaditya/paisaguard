from collections.abc import Iterable
from decimal import Decimal

from ..money import round_money
from .schemas import SavingsSimulation, SubscriptionCandidate


def annual_total(records: Iterable[SubscriptionCandidate]) -> Decimal:
    return sum((r.annual_projection for r in records if r.eligible), Decimal("0.00"))


def simulate(records: Iterable[SubscriptionCandidate],
             selected_ids: Iterable[str]) -> SavingsSimulation:
    """Potential future savings assuming unchanged rates and no cancellation fees."""
    by_id = {r.subscription_id: r for r in records}
    chosen = tuple(dict.fromkeys(selected_ids))
    for key in chosen:
        if key not in by_id or not by_id[key].eligible:
            raise ValueError(f"Unknown or ineligible subscription: {key}")
    existing = annual_total(by_id.values())
    savings = annual_total(by_id[key] for key in chosen)
    revised = existing - savings
    return SavingsSimulation(
        existing_monthly=round_money(existing / 12), existing_annual=existing,
        selected_ids=chosen, potential_monthly_savings=round_money(savings / 12),
        potential_annual_savings=savings, revised_monthly=round_money(revised / 12),
        revised_annual=revised,
    )
