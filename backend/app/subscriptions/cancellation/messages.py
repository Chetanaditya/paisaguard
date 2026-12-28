from decimal import Decimal

from ...money import format_inr
from .providers import Provider


def cancellation_request(provider: Provider, amount: Decimal) -> str:
    gym = provider.provider_id == "gym_membership"
    team = "Membership Support Team" if gym else "Support Team"
    subject = "my subscription"
    if gym:
        subject = "my gym membership"
    elif provider.provider_id != "unknown":
        subject = f"my {provider.display_name} subscription"
    payment = "membership payment" if gym else "payment"
    return (
        f"Dear {team},\n\n"
        f"Please cancel {subject} and disable future automatic renewals.\n\n"
        f"My latest {payment} was {format_inr(amount)}.\n\n"
        "Please let me know when cancellation would take effect, whether a notice period "
        "applies and whether any further payments are due.\n\n"
        "Please confirm in writing once you have processed my request.\n\n"
        "Thank you."
    )
