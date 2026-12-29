import hashlib
import json
from datetime import date
from pathlib import Path
from time import monotonic
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from fastapi.responses import JSONResponse

from ..errors import ApiError
from ..explanation_source import subscription_source
from ..explanations import Action, Explanations, NO_STORE, Revision, read_action, respond, unavailable
from ..offers import validate_upload
from .cancellation.models import Assistance, AssistanceRequest
from .cancellation.service import assist
from .insights import RecommendationResult
from .models import Recalculate, Review, Selection
from .preferences import RecommendationRequest
from .recommendations import recommend
from .schemas import SavingsSimulation, Statement
from .service import TTL
from .simulation import simulate

router = APIRouter(prefix="/api/subscriptions", tags=["Subscriptions"])
COOKIE = "pg_subscription_review"
AGGREGATE = 30 * 1024 * 1024


def resume_map(raw, size):
    try:
        values = json.loads(raw or "{}")
        if isinstance(values, dict) and all(
            key in {str(i) for i in range(size)} and isinstance(value, str) and value
            for key, value in values.items()
        ):
            return {int(k): v for k, v in values.items()}
    except (ValueError, RecursionError):
        pass
    raise ApiError(422, "invalid_resume", "Expected a JSON object keyed by zero-based file index.")


@router.post("/analyze", response_model=Review)
def analyze_uploads(
    request: Request, response: Response,
    files: list[UploadFile] = File(..., min_length=1, max_length=12),
    submission_id: str | None = Form(None, max_length=128),
    resume_job_ids: str | None = Form(None, description='JSON object, e.g. {"0":"resume handle"}'),
    reference_date: date | None = Form(None),
):
    """Upload 1–12 statements for one account. Keep the review cookie for subsequent calls."""
    settings = request.app.state.settings
    service = request.app.state.subscription_service
    resumes = resume_map(resume_job_ids, len(files))
    uploads = []
    total = 0
    for i, file in enumerate(files):
        name = file.filename or ""
        data = file.file.read(settings.max_upload_bytes + 1)
        validate_upload(name, data, settings, f"files[{i}]")
        total += len(data)
        if total > AGGREGATE:
            raise ApiError(413, "upload_limit", "Combined statements exceed 30 MiB.")
        uploads.append((hashlib.sha256(data).hexdigest(), "statement" + Path(name).suffix, data))
    previous = request.cookies.get(COOKIE)
    token, session = service.session(previous, create=True)
    try:
        result = service.process(session, uploads, resumes, submission_id, reference_date,
                                 initial=previous != token)
    except ApiError as exc:
        if exc.code == "in_progress":
            raise
        result = response = JSONResponse(status_code=exc.status_code, content={
            "error": {"code": exc.code, "message": exc.message, "details": exc.details}
        })
    response.set_cookie(COOKIE, token, max_age=TTL, httponly=True, samesite="strict",
                        secure=settings.production or request.url.scheme == "https", path="/api/subscriptions")
    return result


@router.post("/recalculate", response_model=Review)
def recalculate(request: Request, body: Recalculate):
    """Supply statements in response order. Preserve evidence, row order and original narration."""
    _, session = request.app.state.subscription_service.session(request.cookies.get(COOKIE))
    with session.lock:
        result = session.recalculate(body)
        if body.analysis_id in session.reviews:
            request.app.state.explanations.invalidate(session.explanation_revisions.get(body.analysis_id))
            session.explanation_revisions[body.analysis_id] = None
        return result


@router.post("/explanation")
def subscription_explanation(request: Request, response: Response,
                             action: Annotated[Action, Depends(read_action)]):
    _, session = request.app.state.subscription_service.session(request.cookies.get(COOKIE))
    service: Explanations = request.app.state.explanations
    with session.lock:
        review = session.get(action.revision)
        if action.operation == "clear":
            service.invalidate(session.explanation_revisions.get(action.revision))
            session.explanation_revisions[action.revision] = None
            return Response(status_code=204, headers=NO_STORE)
        if not review.complete or not review.analysis:
            raise unavailable()
        if action.revision not in session.explanation_revisions:
            session.explanation_revisions[action.revision] = Revision(subscription_source(review), monotonic() + TTL)
        revision = session.explanation_revisions[action.revision]
        if revision is None:
            raise unavailable()
    return respond(service, revision, action, response)


@router.post("/simulate", response_model=SavingsSimulation)
def simulate_selection(request: Request, body: Selection):
    """Estimate potential future savings. This performs no cancellation."""
    _, session = request.app.state.subscription_service.session(request.cookies.get(COOKIE))
    with session.lock:
        review = session.get(body.analysis_id)
    try:
        return simulate(review.analysis.candidates, body.selected_ids)
    except ValueError:
        raise ApiError(422, "invalid_selection", "Unknown or ineligible subscription.") from None


@router.post("/cancellation-assistance", response_model=Assistance, response_model_exclude_none=True)
def cancellation_assistance(request: Request, body: AssistanceRequest):
    """Preview cancellation steps and a draft message without taking action."""
    _, session = request.app.state.subscription_service.session(request.cookies.get(COOKIE))
    with session.lock:
        review = session.get(body.analysis_id)
    return assist(review, body)


@router.post("/recommendations", response_model=RecommendationResult)
def recommendations(request: Request, body: RecommendationRequest):
    """Review opportunities and optional savings estimates. No cancellation is performed."""
    _, session = request.app.state.subscription_service.session(request.cookies.get(COOKIE))
    with session.lock:
        review = session.get(body.analysis_id)
    if not review.complete or not review.analysis:
        raise ApiError(422, "incomplete_review", "Complete the statement review first.")
    periods = [Statement(start=d.start, end=d.end, transactions=d.transactions)
               for d in review.documents]
    try:
        return recommend(review.analysis, periods, body.choices(),
                         threshold=body.high_cost_threshold_percent, window=body.renewal_window_days)
    except ValueError as exc:
        raise ApiError(422, "invalid_preferences", str(exc)) from None
