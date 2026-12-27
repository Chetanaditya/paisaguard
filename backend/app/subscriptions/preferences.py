from decimal import Decimal, InvalidOperation
from typing import Annotated

from pydantic import BeforeValidator, Field, model_validator

from ..money import parse_inr, round_money
from .schemas import Name, Record


def _target(value):
    try:
        amount = parse_inr(value)
        if amount < 0 or amount != round_money(amount):
            raise ValueError("Use a non-negative savings target in rupees and paise.")
        return round_money(amount)
    except (TypeError, InvalidOperation) as exc:
        raise ValueError("Use a decimal string or integer for the savings target.") from exc


Target = Annotated[Decimal, BeforeValidator(_target)]
Identifiers = Annotated[tuple[Name, ...], Field(max_length=2000)]


class Preferences(Record):
    essential_ids: Identifiers = ()
    protected_ids: Identifiers = ()
    rarely_used_ids: Identifiers = ()
    dismissed_recommendation_ids: Identifiers = ()
    monthly_savings_target: Target | None = None

    @property
    def protected(self):
        return set(self.essential_ids) | set(self.protected_ids)

    @model_validator(mode="after")
    def validate_choices(self):
        for ids in (self.essential_ids, self.protected_ids, self.rarely_used_ids,
                    self.dismissed_recommendation_ids):
            if len(ids) != len(set(ids)):
                raise ValueError("Duplicate identifiers are not allowed.")
        if self.protected.intersection(self.rarely_used_ids):
            raise ValueError("Essential or protected subscriptions cannot also be marked rarely used.")
        return self


class RecommendationRequest(Record):
    analysis_id: Name
    preferences: Preferences | None = None
    monthly_savings_target: Target | None = None
    dismissed_recommendation_ids: Identifiers = ()
    high_cost_threshold_percent: Decimal = Field(default=Decimal(30), gt=0, le=100)
    renewal_window_days: int = Field(default=30, ge=1, le=365, strict=True)

    def choices(self):
        prefs = self.preferences or Preferences()
        target = self.monthly_savings_target
        if target is not None and prefs.monthly_savings_target not in (None, target):
            raise ValueError("Conflicting monthly savings targets.")
        return Preferences(
            essential_ids=prefs.essential_ids, protected_ids=prefs.protected_ids,
            rarely_used_ids=prefs.rarely_used_ids,
            monthly_savings_target=prefs.monthly_savings_target if target is None else target,
            dismissed_recommendation_ids=(
                prefs.dismissed_recommendation_ids + self.dismissed_recommendation_ids
            ),
        )
