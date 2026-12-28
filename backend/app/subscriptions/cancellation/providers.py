"""Direct routes keyed by the subscription engine's canonical merchant names."""
from datetime import date

from ..merchants import ALIASES
from ..schemas import Merchant, Record
from .models import Channel, Guidance

CHECKED = date(2026, 12, 28)


class Provider(Record):
    provider_id: str
    display_name: str
    direct: Guidance
    routes: tuple[Channel, ...] = ("direct", "google_play", "apple", "third_party")


UNKNOWN = Provider(
    provider_id="unknown", display_name="Subscription",
    direct=Guidance(
        support_may_be_required=True,
        instructions=("Identify the provider from your receipt or account.",
                      "Use its official support channel to ask how to stop renewal."),
    ),
)

DIRECTORY = {
    "netflix": Provider(
        provider_id="netflix", display_name="Netflix",
        direct=Guidance(
            verification_status="verified", last_verified=CHECKED,
            official_help_url="https://help.netflix.com/en/node/407",
            management_url="https://www.netflix.com/cancelplan",
            instructions=("Sign in to Netflix and open Manage your membership.",
                          "Choose Cancel, then Finish Cancellation.",
                          "Check your account for the end date."),
            considerations=("If Cancel is missing, check your account for a billing partner.",),
            alternatives=("Check whether your plan allows a pause.",),
        ),
    ),
    "spotify": Provider(
        provider_id="spotify_premium", display_name="Spotify Premium",
        direct=Guidance(
            verification_status="verified", last_verified=CHECKED,
            official_help_url="https://support.spotify.com/in-en/article/cancel-premium/",
            instructions=("Sign in to your Spotify account page.",
                          "Choose Cancel plan in Your plan or Manage your plan.",
                          "Continue until Spotify displays confirmation."),
            considerations=("Only the plan manager can cancel a shared plan for everyone.",),
            alternatives=("Consider Spotify Free.",),
        ),
    ),
    "canva pro": Provider(
        provider_id="canva_pro", display_name="Canva Pro",
        direct=Guidance(
            verification_status="verified", last_verified=CHECKED,
            official_help_url="https://www.canva.com/help/cancel-canva-plan/",
            instructions=("Sign in to the Canva account or team that owns the plan.",
                          "Open your profile menu on the home page.",
                          "Go to Settings, then Billing.",
                          "Choose Cancel plan under your plan and follow the prompts to confirm."),
            considerations=("Check when paid features will end before switching to Canva Free.",),
            alternatives=("Check whether you can pause the plan for three months. It resumes automatically.",),
        ),
    ),
    "amazon prime": Provider(
        provider_id="amazon_prime_india", display_name="Amazon Prime India",
        direct=Guidance(
            verification_status="support_only", last_verified=CHECKED,
            official_help_url="https://www.aboutamazon.in/news/operations/contact-amazon-india-customer-service",
            support_may_be_required=True,
            instructions=("Use Amazon India's official guide to reach Customer Service.",
                          "Sign in and ask about ending Prime renewal and the effective date."),
            considerations=("The guide covers support access only. Confirm the procedure with Amazon.",),
        ),
    ),
    "gym membership": Provider(
        provider_id="gym_membership", display_name="Gym membership",
        direct=Guidance(
            support_may_be_required=True,
            instructions=("Check your membership agreement for notice and minimum term requirements.",
                          "Ask the gym which cancellation method it accepts.",
                          "Request written confirmation of the final payment and access date."),
            alternatives=("Ask whether a membership freeze is available.",),
        ),
    ),
}


def provider_for(merchant: Merchant) -> Provider:
    # identify() has already resolved aliases. Never match fragments of a narration.
    if merchant.category == "fitness":
        return DIRECTORY["gym membership"]
    if merchant.key in DIRECTORY and ALIASES[merchant.key][0] == merchant.category:
        return DIRECTORY[merchant.key]
    return UNKNOWN
