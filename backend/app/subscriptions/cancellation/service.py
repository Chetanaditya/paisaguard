from ...errors import ApiError
from ..models import Review
from ..simulation import simulate
from .guidance import guidance_for
from .messages import cancellation_request
from .models import Assistance, AssistanceRequest
from .providers import provider_for


def assist(review: Review, request: AssistanceRequest) -> Assistance:
    if not review.complete or review.analysis is None:
        raise ApiError(422, "incomplete_review", "Complete the statement review first.")
    records = review.analysis.candidates
    record = next((r for r in records if r.subscription_id == request.subscription_id), None)
    if record is None or not record.eligible:
        raise ApiError(422, "invalid_selection", "Unknown or ineligible subscription.")
    payment = record.observations[-1].amount
    if payment is None or record.normalized_monthly_estimate is None or not record.frequency:
        raise ApiError(422, "incomplete_review", "Complete the subscription details first.")

    savings = simulate(records, [record.subscription_id])
    provider = provider_for(record.merchant)
    channel = request.billing_channel
    guidance = guidance_for(provider, channel)
    warnings = ["Potential savings depend on future charges and cancellation terms. "
                "No refund or savings are guaranteed."]
    if record.frequency != "monthly":
        warnings.append("Monthly figures are averages. The observed payment is "
                        f"{record.frequency}, and the average is not a cash refund.")
    if channel == "unknown":
        warnings.append("Confirm who bills you before choosing a route.")

    return Assistance(
        subscription_id=record.subscription_id, provider_id=provider.provider_id,
        display_name=provider.display_name, current_observed_payment=payment,
        billing_frequency=record.frequency,
        normalized_monthly_expenditure=record.normalized_monthly_estimate,
        annualized_expenditure=record.annual_projection,
        potential_monthly_savings=savings.potential_monthly_savings,
        potential_annual_savings=savings.potential_annual_savings,
        estimated_next_renewal=record.renewal.estimated_date if record.renewal else None,
        billing_channel=channel,
        billing_channel_provenance=("user_provided" if "billing_channel" in request.model_fields_set
                                    else "default"),
        supported_routes=provider.routes, guidance=guidance,
        source_references=(guidance.official_help_url,) if guidance.official_help_url else (),
        cancellation_request=cancellation_request(provider, payment),
        warnings=warnings,
        disclaimer="Guidance only. PaisaGuard has not sent a request, cancelled a subscription "
                   "or changed a payment mandate. No savings have been realized.",
    )
