from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import Field

from .planner import SavingsPlan
from .schemas import Amount, Name, Record, Transaction


class Evidence(Record):
    document_id: str
    date: date
    amount: Amount
    reference: str | None
    transaction_id: str | None
    page: int | None

    @classmethod
    def from_row(cls, row: Transaction):
        return cls(**row.model_dump(include=set(cls.model_fields)))


class Alternative(Record):
    keep_ids: tuple[str, ...]
    discontinue_id: str
    potential_monthly_savings: Amount
    potential_annual_savings: Amount
    requires_confirmation: bool = True


class Recommendation(Record):
    recommendation_id: Name
    category: Literal["price_increase", "possible_duplicate", "overlap", "high_cost",
                      "upcoming_renewal", "payment_missing", "rarely_used"]
    subscription_ids: tuple[Name, ...] = Field(min_length=1)
    title: Name
    explanation: Name
    recommended_action: Name
    priority: Literal["high", "medium", "low"]
    evidence: tuple[Evidence, ...] = Field(min_length=1)
    basis: Literal["observed_fact", "estimated_opportunity", "user_preference", "information"]
    confidence: Literal["observed", "possible", "estimated", "user_confirmed"]
    potential_monthly_savings: Amount | None = None
    potential_annual_savings: Amount | None = None
    potential_one_time_recovery: Amount | None = None
    requires_confirmation: bool = False
    eligible_for_plan: bool = False
    alternatives: tuple[Alternative, ...] = ()
    combined_monthly: Amount | None = None
    combined_annual: Amount | None = None
    spending_share_percent: Decimal | None = None
    estimated_renewal: date | None = None
    projected_payment: Amount | None = None


class RecommendationResult(Record):
    existing_monthly: Amount
    existing_annual: Amount
    recommendations: tuple[Recommendation, ...]
    one_time_opportunities: tuple[Recommendation, ...]
    alerts: tuple[Recommendation, ...]
    plan: SavingsPlan | None
    warnings: tuple[str, ...]
    notice: str = "Savings are estimates. No subscriptions have been cancelled."
