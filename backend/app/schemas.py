"""Pydantic request/response models for the backend and Sarvam layer."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    environment: str
    # Boolean only: whether a Sarvam key is configured. The key is never sent.
    sarvam_configured: bool


class FinancialExtractionRequest(BaseModel):
    """Text to interpret plus the exact fields to extract from it."""

    text: str = Field(min_length=1, max_length=60_000)
    fields: list[str] = Field(min_length=1, max_length=40)
    instruction: str | None = Field(default=None, max_length=500)

    @field_validator("fields")
    @classmethod
    def _clean_fields(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            name = item.strip()
            if not name:
                raise ValueError("field names must not be empty")
            if name not in cleaned:
                cleaned.append(name)
        return cleaned


class FinancialExtractionResult(BaseModel):
    values: dict[str, Any]
    missing_fields: list[str]
    ambiguous_fields: list[str]
    model: str


class EvidenceExplanationRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1_000)
    evidence: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("evidence")
    @classmethod
    def _clean_evidence(cls, value: list[str]) -> list[str]:
        return [item.strip()[:4_000] for item in value if item.strip()]


class DocumentJobResponse(BaseModel):
    job_id: str
    status: str
    run_id: str | None = None


class DocumentStatusResponse(BaseModel):
    job_id: str
    status: str
    phase: str | None = None
    progress: float | None = None
