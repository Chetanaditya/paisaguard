from .models import Channel, Guidance
from .providers import CHECKED, Provider

ROUTES = {
    "google_play": Guidance(
        verification_status="verified", last_verified=CHECKED,
        official_help_url="https://support.google.com/googleplay/answer/7018481",
        management_url="https://play.google.com/store/account/subscriptions",
        instructions=("Sign in with the Google Account used for the purchase.",
                      "Open Subscriptions in Google Play on Android and select the plan.",
                      "Tap Cancel subscription and follow the prompts."),
        considerations=("Uninstalling the app does not stop billing.",),
    ),
    "apple": Guidance(
        verification_status="verified", last_verified=CHECKED,
        official_help_url="https://support.apple.com/en-in/118428",
        instructions=("On iPhone or iPad, open Settings and tap your name.",
                      "Open Subscriptions and select the plan.",
                      "Tap Cancel Subscription if available and check the expiry date."),
        considerations=("If the plan is missing, check the Apple Account on your receipt.",),
    ),
    "third_party": Guidance(
        support_may_be_required=True,
        instructions=("Identify the billing organization on your receipt or purchase history.",
                      "Contact its official support team to request cancellation.",
                      "Ask for written confirmation of the effective date."),
    ),
    "unknown": Guidance(
        support_may_be_required=True,
        instructions=("Check your receipt, subscription account or purchase history for the biller.",
                      "Choose direct only if the service itself bills you. For a store purchase, "
                      "choose the store named on the receipt.",
                      "For another organization, choose third-party billing and contact that organization."),
        considerations=("The merchant name alone cannot confirm who manages billing.",),
    ),
}


def guidance_for(provider: Provider, channel: Channel) -> Guidance:
    route = provider.direct if channel == "direct" else ROUTES[channel]
    return route.model_copy(update={
        "considerations": (*route.considerations,
                           "Confirm notice periods, fees, remaining payments and access with the provider."),
        "alternatives": route.alternatives or ("Ask whether a lower-cost plan is available.",),
    })
