from decimal import Decimal

from ..money import round_money
from .preferences import Preferences
from .schemas import Amount, SavingsSimulation, SubscriptionSummary
from .simulation import simulate

MAX_STATES = 4096


class SavingsPlan(SavingsSimulation):
    monthly_savings_target: Amount | None
    target_achieved: bool | None
    target_progress_percent: Decimal | None
    monthly_shortfall: Amount | None
    monthly_excess: Amount | None
    reduction_percent: Decimal | None
    selection_reasons: dict[str, str]
    explanation: str
    requires_confirmation: bool = True
    search_limited: bool


def _choose(records, target):
    """Minimize count, then excess. Use annual paise to avoid per-item rounding."""
    ordered = sorted(records, key=lambda r: (-r.annual_projection, r.subscription_id))
    if target is None:
        return tuple(r.subscription_id for r in ordered), False
    if not target:
        return (), False

    # Largest first gives a feasible minimum-count fallback even if the sparse
    # subset-sum search reaches its memory bound. Half a monthly paise is 6 annually.
    threshold = int(target * 1200) - 6
    items = [(int(r.annual_projection * 100), r.subscription_id) for r in ordered]
    total = 0
    chosen = []
    for cost, key in items:
        total += cost
        chosen.append(key)
        if total >= threshold:
            break
    if total < threshold or len(chosen) == len(items):
        return tuple(chosen), False

    count = len(chosen)
    best = (total, tuple(sorted(chosen)))
    states = {0: ()}
    for cost, key in sorted(items, key=lambda item: item[1]):
        for subtotal, ids in tuple(states.items()):
            amount = subtotal + cost
            option = ids + (key,)
            if amount >= threshold:
                best = min(best, (amount, option))
            elif len(option) < count:
                old = states.get(amount)
                if old is None or (len(option), option) < (len(old), old):
                    states[amount] = option
            if len(states) > MAX_STATES:
                return best[1], True
    return best[1], False


def plan(summary: SubscriptionSummary, preferences: Preferences) -> SavingsPlan | None:
    target = preferences.monthly_savings_target
    rare = set(preferences.rarely_used_ids) - preferences.protected
    if not rare and target is None:
        return None
    eligible = [r for r in summary.candidates
                if r.eligible and r.subscription_id in rare and r.annual_projection > 0]
    selected, limited = _choose(eligible, target)
    result = simulate(summary.candidates, selected)
    delta = result.potential_monthly_savings - target if target is not None else None
    explanation = "No subscriptions have been cancelled. Future savings are estimates."
    if delta is not None and delta < 0:
        explanation += " Reaching your target requires additional choices from you."
    elif target is not None and selected:
        explanation += " These choices meet your target with the fewest subscriptions marked rarely used."
    return SavingsPlan(
        **result.model_dump(), monthly_savings_target=target,
        target_achieved=delta >= 0 if delta is not None else None,
        target_progress_percent=round_money(result.potential_monthly_savings * 100 / target)
        if target else None,
        monthly_shortfall=max(-delta, 0) if delta is not None else None,
        monthly_excess=max(delta, 0) if delta is not None else None,
        reduction_percent=round_money(result.potential_annual_savings * 100 / result.existing_annual)
        if result.existing_annual else None,
        selection_reasons={key: "You marked this subscription as rarely used." for key in selected},
        explanation=explanation, search_limited=limited,
    )
