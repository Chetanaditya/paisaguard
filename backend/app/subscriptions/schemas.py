from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from ..money import round_money

Money = Annotated[Decimal, BeforeValidator(round_money)]
Amount = Annotated[Money, Field(ge=0)]
Name = Annotated[str, Field(pattern=r"\S")]
Category = Literal["entertainment", "music", "software", "fitness", "cloud",
                   "education", "other", "non_subscription", "uncertain"]


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Correction(Record):
    field: Name
    original_value: str | None
    corrected_by: Name


class Transaction(Record):
    transaction_id: Name | None = None
    date: date
    merchant: Name
    narration: Name
    amount: Amount | None = None
    direction: Literal["debit", "credit"]
    reference: Name | None = None
    method: str | None = None
    currency: Literal["INR"] = "INR"
    document_id: Name
    excerpt: Name
    page: int | None = Field(default=None, ge=1)
    corrections: tuple[Correction, ...] = ()


class Statement(Record):
    start: date
    end: date
    transactions: tuple[Transaction, ...]

    @model_validator(mode="after")
    def check_period(self):
        if self.start > self.end or any(
            not self.start <= t.date <= self.end for t in self.transactions
        ):
            raise ValueError("Invalid statement period or transaction outside period")
        return self


class Merchant(Record):
    key: Name
    category: Category


class RenewalEstimate(Record):
    estimated_date: date


class RecurringPayment(Record):
    merchant: Merchant
    observations: tuple[Transaction, ...] = Field(min_length=1)
    confidence: Literal["strong", "possible", "insufficient"]
    frequency: Literal["monthly", "quarterly", "annual"] | None
    renewal: RenewalEstimate | None


class SubscriptionCandidate(RecurringPayment):
    subscription_id: Name
    annual_projection: Amount | None
    normalized_monthly_estimate: Amount | None

    @property
    def eligible(self):
        return (self.confidence == "strong"
                and self.merchant.category not in ("uncertain", "non_subscription")
                and self.annual_projection is not None)


class PriceChange(Record):
    merchant: Merchant
    previous: Amount
    current: Amount
    difference: Amount
    percentage: Decimal | None
    observed_date: date
    projected_annual_impact: Money
    sources: tuple[Transaction, Transaction]


class PotentialDuplicate(Record):
    merchant: Merchant
    original: Transaction
    extra: Transaction


class Findings(Record):
    possible_duplicates: tuple[PotentialDuplicate, ...]
    observed_changes: tuple[PriceChange, ...]
    missing_amounts: tuple[Transaction, ...]


class SubscriptionSummary(Record):
    reference_date: date
    candidates: tuple[SubscriptionCandidate, ...]
    excluded_ids: tuple[str, ...]
    likely_count: int
    uncertain_count: int
    normalized_monthly: Amount
    projected_annual: Amount
    observed_by_month: dict[str, Amount]
    total_observed: Amount
    observed_increases: int
    projected_annual_change: Money
    findings: Findings


class SavingsSimulation(Record):
    existing_monthly: Amount
    existing_annual: Amount
    selected_ids: tuple[str, ...]
    potential_monthly_savings: Amount
    potential_annual_savings: Amount
    revised_monthly: Amount
    revised_annual: Amount
