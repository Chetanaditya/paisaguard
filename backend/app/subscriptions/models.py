from datetime import date
from decimal import InvalidOperation
from typing import Literal

from pydantic import Field, field_validator

from .insights import RecommendationResult
from .schemas import Record, Statement, SubscriptionSummary, Transaction


class Block(Record):
    page: int | None = None
    block_id: str | None = None
    reading_order: int | None = None
    text: str
    coordinates: list | dict | None = None
    bbox_norm: list | None = None


class Document(Record):
    document_id: str
    resume_job_id: str | None = None
    status: Literal["complete", "partial", "insufficient_evidence", "failed"]
    error_code: str | None = None
    warnings: tuple[str, ...] = ()
    start: date | None = None
    end: date | None = None
    masked_account: str | None = None
    bank: str | None = None
    currency: Literal["INR"] | None = None
    transactions: tuple[Transaction, ...] = ()
    extracted_count: int = 0
    candidate_count: int | None = None
    recovered_count: int = 0
    discarded_model_count: int | None = 0
    verified_source_count: int = 0
    blocking_reasons: tuple[str, ...] = ()
    unresolved_count: int = 0
    evidence_available: bool = False
    evidence: tuple[Block, ...] = ()


class Review(Record):
    analysis_id: str | None = None
    documents: tuple[Document, ...]
    complete: bool
    warnings: tuple[str, ...] = ()
    analysis: SubscriptionSummary | None = None
    recommendations: RecommendationResult | None = None


class Recalculate(Record):
    analysis_id: str
    statements: list[Statement] = Field(min_length=1, max_length=12)
    reference_date: date | None = None

    @field_validator("statements", mode="wrap")
    @classmethod
    def check_amounts(cls, values, handler):
        try:
            return handler(values)
        except (TypeError, InvalidOperation) as exc:
            raise ValueError("Supply a valid INR decimal string or integer.") from exc


class Selection(Record):
    analysis_id: str
    selected_ids: list[str] = Field(max_length=500)
