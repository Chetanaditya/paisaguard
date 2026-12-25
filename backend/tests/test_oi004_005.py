"""Regression tests for OI-004 (standard Document AI result retrieval) and
OI-005 (401 vs 403 classification), plus mocked job-recovery verification.

All Sarvam responses are fakes; the conftest guards (blocked sockets/DNS,
real SDK construction forbidden) ensure zero live calls and zero credits.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from backend.app.config import Settings
from backend.app.errors import ApiError
from backend.app.offers import OfferAnalysisService, _text_from_results
from backend.app.sarvam_client import SarvamGateway
from backend.app.schemas import FinancialExtractionRequest


class FakeApiError(Exception):
    def __init__(self, status_code: int) -> None:
        super().__init__("fake upstream failure")
        self.status_code = status_code


class ForbiddenError(Exception):
    status_code = 403


class FakeCompletions:
    def __init__(self, content: str) -> None:
        self.content = content
        self.calls = 0

    def __call__(self, **kwargs: Any) -> Any:
        self.calls += 1
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))]
        )


class FakeDocAi:
    """Standard (digitise) Parse results: documents -> pages -> blocks."""

    def __init__(self) -> None:
        self.parse_calls = 0
        self.get_results_kwargs: list[dict[str, Any]] = []

    def parse(self, **kwargs: Any) -> Any:
        self.parse_calls += 1
        return SimpleNamespace(job_id="job-new", status="queued", run_id="run-1")

    def get_status(self, job_id: str) -> Any:
        return SimpleNamespace(job_id=job_id, status="completed", phase=None, progress=None)

    def get_results(self, job_id: str, **kwargs: Any) -> Any:
        self.get_results_kwargs.append(kwargs)
        return SimpleNamespace(
            job_id=job_id,
            status="completed",
            type="digitise",
            documents=[
                {
                    "pages": [
                        {
                            "blocks": [
                                {"text": "Cash price: 30,000", "layout": "paragraph"},
                                {"text": "Total payable: 32,498"},
                            ]
                        }
                    ]
                }
            ],
        )


def make_gateway(client: SimpleNamespace) -> tuple[SarvamGateway, Settings]:
    settings = Settings(sarvam_api_key="test-dummy-key-not-real")
    return SarvamGateway(settings, client=client, sleep=lambda _s: None), settings


def fake_client(completions: FakeCompletions | None = None, doc_ai: FakeDocAi | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        chat=SimpleNamespace(completions=completions or FakeCompletions("{}")),
        doc_ai=doc_ai or FakeDocAi(),
    )


# ---------------- OI-004: standard result retrieval ----------------


def test_oi004_poll_omits_include_sources_by_default() -> None:
    doc_ai = FakeDocAi()
    gateway, _ = make_gateway(fake_client(doc_ai=doc_ai))
    results = gateway.poll_document("job-123")
    assert doc_ai.get_results_kwargs, "get_results was not called"
    for kwargs in doc_ai.get_results_kwargs:
        assert kwargs.get("include") is None  # omitted, never "sources"
    # Standard nested evidence is preserved untouched.
    assert results["documents"][0]["pages"][0]["blocks"][1]["text"] == "Total payable: 32,498"


def test_oi004_text_extracted_from_nested_blocks_without_source_metadata() -> None:
    results = {
        "documents": [
            {
                "pages": [
                    {
                        "blocks": [
                            {"text": "Monthly EMI: 2,500", "bbox": [0, 0, 10, 10]},
                            {"text": "Processing fee: 999"},
                        ]
                    }
                ]
            }
        ]
        # deliberately no source_map / provenance metadata
    }
    text = _text_from_results(results)
    assert "Monthly EMI: 2,500" in text
    assert "Processing fee: 999" in text


def test_oi004_text_extraction_flat_shape_still_works() -> None:
    results = {"documents": [{"text": "legacy flat text"}]}
    assert _text_from_results(results) == "legacy flat text"


def test_oi004_missing_evidence_does_not_fabricate_text() -> None:
    assert _text_from_results({}) == "{}"
    text = _text_from_results({"documents": [{"pages": [{"blocks": [{}]}]}]})
    assert text == '{"documents": [{"pages": [{"blocks": [{}]}]}]}'


# ---------------- OI-005: 401 vs 403 classification ----------------


def _extract(gateway: SarvamGateway) -> ApiError:
    try:
        gateway.extract_financial_fields(
            FinancialExtractionRequest(text="bill", fields=["total"])
        )
    except ApiError as exc:
        return exc
    raise AssertionError("expected ApiError")


def test_oi005_401_is_authentication_failure() -> None:
    gateway, _ = make_gateway(fake_client())

    def _raise(**kwargs: Any) -> Any:
        raise FakeApiError(401)

    gateway._client.chat.completions = _raise
    error = _extract(gateway)
    assert error.code == "sarvam_auth_failed"
    assert error.status_code == 502
    assert "could not authenticate" in error.message


def test_oi005_403_is_forbidden_not_auth_failure() -> None:
    gateway, _ = make_gateway(fake_client())

    def _raise_403(**kwargs: Any) -> Any:
        raise FakeApiError(403)

    gateway._client.chat.completions = _raise_403
    error = _extract(gateway)
    assert error.code == "sarvam_forbidden"
    assert error.code != "sarvam_auth_failed"
    assert error.status_code == 502
    assert "permission" in error.message
    assert "could not authenticate" not in error.message


def test_oi005_forbidden_error_type_maps_to_forbidden() -> None:
    gateway, _ = make_gateway(fake_client())

    def _raise(**kwargs: Any) -> Any:
        raise ForbiddenError()

    gateway._client.chat.completions = _raise
    error = _extract(gateway)
    assert error.code == "sarvam_forbidden"


# ---------------- Job recovery (mocked): resume without resubmission ----------------


def _extraction_json() -> str:
    return json.dumps(
        {
            "values": {
                "description": "Galaxy S24 Ultra 512GB",
                "provider": "Store",
                "cash_price": "30000",
                "monthly_emi": "2500",
                "installments": "12",
                "charges": [],
            },
            "missing_fields": [],
            "ambiguous_fields": [],
        }
    )


def test_recovery_resumes_completed_job_without_resubmitting_offer_a() -> None:
    doc_ai = FakeDocAi()
    gateway, settings = make_gateway(
        fake_client(completions=FakeCompletions(_extraction_json()), doc_ai=doc_ai)
    )
    service = OfferAnalysisService(gateway, settings)

    response = service.analyze(
        ("fixture_a_smartphone_quotation.pdf", b"%PDF-offer-a"),
        ("fixture_b_smartphone_quotation.pdf", b"%PDF-offer-b"),
        job_a="01a2ae1e-7678-7696-aa88-d059ed06b908",
    )

    # Offer A resumed the existing job: only Offer B was submitted (mocked).
    assert doc_ai.parse_calls == 1
    assert doc_ai.get_results_kwargs  # results retrieved for the resumed job
    assert all(k.get("include") is None for k in doc_ai.get_results_kwargs)
    assert response.offer_a.calculation.total_installments == "30000.00"
