"""Short-lived, in-process review sessions. Only opaque handles leave this module."""
from collections import defaultdict
from dataclasses import dataclass, field
from secrets import token_urlsafe
from threading import Lock
from time import monotonic

from ..errors import ApiError
from ..explanations import Revision
from .engine import analyze
from .extraction import extract
from .models import Document, Review
from .recommendations import recommend
from .schemas import Correction, Statement

VERSION = "statement-v2"
TTL = 1800


@dataclass
class Job:
    job_id: str
    handle: str = field(default_factory=token_urlsafe)


def reconcile_overlaps(documents):
    """The same dated payment reference cannot support conflicting ledger entries."""
    observations = defaultdict(set)
    for doc in documents:
        for t in doc.transactions:
            if t.reference:
                observations[t.date, t.reference].add((t.narration, t.amount, t.direction))
    conflicts = {key for key, values in observations.items() if len(values) > 1}
    for doc in documents:
        count = sum((t.date, t.reference) in conflicts for t in doc.transactions)
        if count and doc.status == "complete":
            reason = "Payment details conflict across overlapping statements."
            yield doc.model_copy(update={
                "status": "partial", "blocking_reasons": (reason,),
                "warnings": (*doc.warnings, reason), "unresolved_count": count,
                "verified_source_count": doc.verified_source_count - count,
            })
        else:
            yield doc


@dataclass
class Session:
    touched: float = field(default_factory=monotonic)
    lock: Lock = field(default_factory=Lock)
    jobs: dict[str, Job] = field(default_factory=dict)
    cache: dict[tuple[str, str], Document] = field(default_factory=dict)
    failures: dict[str, ApiError] = field(default_factory=dict)
    submissions: dict[str, tuple] = field(default_factory=dict)
    completed: dict[str, str] = field(default_factory=dict)
    reviews: dict[str, Review] = field(default_factory=dict)
    explanation_revisions: dict[str, Revision | None] = field(default_factory=dict)

    def get(self, analysis_id):
        if analysis_id not in self.reviews:
            raise ApiError(404, "unknown_analysis", "Analysis unavailable in this session.")
        return self.reviews[analysis_id]

    def review(self, documents, reference):
        warnings = []
        for attr in ("masked_account", "bank"):
            if len({getattr(d, attr) for d in documents if getattr(d, attr)}) > 1:
                raise ApiError(422, "account_mismatch", "Statements identify different accounts.")
        if any(not d.masked_account for d in documents):
            warnings.append("Account identity could not be verified for every statement.")
        documents = tuple(reconcile_overlaps(documents))
        blocked = []
        for i, document in enumerate(documents, 1):
            if document.status != "complete" or document.blocking_reasons:
                reasons = document.blocking_reasons or document.warnings or (document.status,)
                blocked.append(f"Statement {i}: {' '.join(reasons)}")
        if blocked:
            warnings.extend(blocked)
            return Review(documents=documents, complete=False, warnings=warnings)
        statements = [Statement(start=d.start, end=d.end, transactions=d.transactions)
                      for d in documents]
        summary = analyze(statements, reference)
        review = Review(analysis_id=token_urlsafe(), documents=documents, complete=True,
                        warnings=warnings, analysis=summary,
                        recommendations=recommend(summary, statements))
        if len(self.reviews) >= 32:
            oldest = next(iter(self.reviews))
            self.reviews.pop(oldest)
            revision = self.explanation_revisions.pop(oldest, None)
            if revision:
                revision.active = False
        self.reviews[review.analysis_id] = review
        return review

    def recalculate(self, request):
        old = self.get(request.analysis_id)
        if len(request.statements) != len(old.documents):
            raise invalid_correction()
        documents = []
        for doc, statement in zip(old.documents, request.statements):
            if (doc.start, doc.end, len(doc.transactions)) != (
                statement.start, statement.end, len(statement.transactions)
            ):
                raise invalid_correction()
            rows = []
            for original, edited in zip(doc.transactions, statement.transactions):
                fields = {"merchant", "amount", "direction", "date", "reference", "method"}
                if original.model_dump(exclude=fields) != edited.model_dump(exclude=fields):
                    raise invalid_correction()
                if edited.amount is None:
                    raise invalid_correction()
                changes = list(original.corrections)
                for name in sorted(fields):
                    value = getattr(original, name)
                    if value != getattr(edited, name):
                        changes.append(Correction(field=name, corrected_by="user",
                                                  original_value=None if value is None else str(value)))
                rows.append(edited.model_copy(update={"corrections": tuple(changes)}))
            documents.append(doc.model_copy(update={"transactions": tuple(rows)}))
        return self.review(documents, request.reference_date or old.analysis.reference_date)


def invalid_correction():
    return ApiError(422, "invalid_correction", "Keep original rows, evidence and statement periods intact.")


class SubscriptionService:
    def __init__(self, gateway):
        self.gateway = gateway
        self.sessions = {}
        self.guard = Lock()
        self.starting = set()

    def session(self, key, create=False):
        with self.guard:
            now = monotonic()
            for token, session in list(self.sessions.items()):
                if now - session.touched > TTL and not session.lock.locked():
                    del self.sessions[token]
            if key not in self.sessions:
                if not create:
                    raise ApiError(404, "unknown_session", "Review session unavailable.")
                if len(self.sessions) >= 128:
                    raise ApiError(429, "session_limit", "Review capacity reached.")
                key = token_urlsafe()
                self.sessions[key] = Session()
            session = self.sessions[key]
            session.touched = now
            return key, session

    def process(self, session, uploads, resumes, submission_id, reference, *, initial=False):
        # Concurrent first posts may arrive before the browser has a session cookie.
        # Reject duplicate work without sharing results between sessions.
        key = (submission_id, tuple(sorted(d for d, _, _ in uploads)))
        if initial:
            with self.guard:
                if key in self.starting:
                    raise ApiError(409, "in_progress", "This upload is being processed.")
                self.starting.add(key)
        try:
            return self._process(session, uploads, resumes, submission_id, reference)
        finally:
            if initial:
                with self.guard:
                    self.starting.remove(key)

    def _process(self, session, uploads, resumes, submission_id, reference):
        if not session.lock.acquire(blocking=False):
            raise ApiError(409, "in_progress", "A review is already running in this session.")
        try:
            for index, handle in resumes.items():
                job = session.jobs.get(uploads[index][0])
                if not job or job.handle != handle:
                    raise ApiError(422, "invalid_resume", "Resume handle does not match this upload.")
            unique = {digest: (name, data) for digest, name, data in uploads}
            if len(set(unique) | session.jobs.keys() | session.failures.keys()) > 36:
                raise ApiError(413, "session_limit", "Statement limit reached for this session.")
            if submission_id:
                signature = (tuple(d for d, _, _ in uploads), reference)
                previous = session.submissions.get(submission_id)
                if previous and previous != signature:
                    raise ApiError(409, "submission_conflict", "Submission already used for different inputs.")
                if not previous and len(session.submissions) >= 64:
                    raise ApiError(429, "session_limit", "Submission limit reached.")
                session.submissions[submission_id] = signature
                existing = session.completed.get(submission_id)
                if existing in session.reviews:
                    return session.reviews[existing]
            documents = []
            for digest, (name, data) in unique.items():
                key = (VERSION, digest)
                if key not in session.cache and digest not in session.failures:
                    try:
                        if digest not in session.jobs:
                            result = self.gateway.submit_parse_document(data, name, no_retry=True)
                            session.jobs[digest] = Job(result.job_id)
                        job = session.jobs[digest]
                        previous = session.cache.get(("statement-v1", digest))
                        evidence = {} if previous else self.gateway.poll_document(job.job_id)
                        session.cache[key] = extract(self.gateway, evidence, digest, job.handle,
                                                     previous=previous)
                    except ApiError as exc:
                        if digest not in session.jobs or exc.code == "sarvam_upstream_error" and (
                            exc.message.startswith("Document processing failed")
                        ):
                            session.failures[digest] = ApiError(exc.status_code, exc.code, exc.message)
                        if len(unique) == 1:
                            job = session.jobs.get(digest)
                            details = {"resume_job_id": job.handle} if job else None
                            raise ApiError(exc.status_code, exc.code, exc.message, details) from None
                        documents.append(self.failed(session, digest, exc))
                        continue
                if digest in session.failures:
                    if len(unique) == 1:
                        raise session.failures[digest]
                    documents.append(self.failed(session, digest, session.failures[digest]))
                else:
                    documents.append(session.cache[key])
            review = session.review(documents, reference)
            if submission_id and review.analysis_id:
                session.completed[submission_id] = review.analysis_id
            return review
        finally:
            session.lock.release()

    @staticmethod
    def failed(session, digest, error):
        job = session.jobs.get(digest)
        return Document(document_id=digest, status="failed", error_code=error.code,
                        warnings=(error.message,), blocking_reasons=(error.message,),
                        resume_job_id=job.handle if job else None)
