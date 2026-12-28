from datetime import date
from typing import Literal

from pydantic import Field

from ..schemas import Amount, Name, Record

Channel = Literal["unknown", "direct", "google_play", "apple", "third_party"]

# Exact destinations only. Even query strings and fragments must match.
HelpURL = Literal[
    "https://help.netflix.com/en/node/407",
    "https://support.spotify.com/in-en/article/cancel-premium/",
    "https://www.canva.com/help/cancel-canva-plan/",
    "https://support.google.com/googleplay/answer/7018481",
    "https://support.apple.com/en-in/118428",
    "https://www.aboutamazon.in/news/operations/contact-amazon-india-customer-service",
]
ManagementURL = Literal[
    "https://www.netflix.com/cancelplan",
    "https://play.google.com/store/account/subscriptions",
]


class AssistanceRequest(Record):
    analysis_id: Name
    subscription_id: Name
    billing_channel: Channel = "unknown"


class Guidance(Record):
    instructions: tuple[Name, ...] = Field(min_length=1)
    verification_status: Literal["verified", "support_only", "general"] = "general"
    last_verified: date | None = None
    official_help_url: HelpURL | None = None
    management_url: ManagementURL | None = None
    support_may_be_required: bool = False
    considerations: tuple[Name, ...] = ()
    alternatives: tuple[Name, ...] = ()


class Assistance(Record):
    subscription_id: Name
    provider_id: Name
    display_name: Name
    current_observed_payment: Amount
    billing_frequency: Literal["monthly", "quarterly", "annual"]
    normalized_monthly_expenditure: Amount
    annualized_expenditure: Amount
    potential_monthly_savings: Amount
    potential_annual_savings: Amount
    estimated_next_renewal: date | None = None
    billing_channel: Channel
    billing_channel_provenance: Literal["user_provided", "default"]
    supported_routes: tuple[Channel, ...]
    guidance: Guidance
    source_references: tuple[HelpURL, ...]
    cancellation_request: Name
    warnings: tuple[Name, ...]
    disclaimer: Name
