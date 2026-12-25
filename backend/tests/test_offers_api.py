"""Mocked Offer Intelligence API tests.

All Document AI / LLM responses come from injected fakes. The conftest
guards (blocked sockets/DNS, real SDK construction forbidden) ensure zero
live Sarvam calls and zero credits spent.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.sarvam_client import SarvamGateway


class FakeApiError(Exception):
    def __init__(self, status_code: int) -> None:
        super().__init__("fake upstream failure")
        self.status_code = status_code


class FakeCompletions:
    """Returns queued extraction JSON payloads, one per call."""

    def __init__(self, contents: list[str]) -> None:
        self.contents = list(contents)
        self.calls: list[dict[str, Any]] = []

    def __call__(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        content = self.contents.pop(0) if len(self.contents) > 1 else self.contents[0]
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )


class FakeDocAi:
    def __init__(self, statuses: list[str] | None = None, exc: Exception | None = None) -> None:
        self.statuses = list(statuses or ["completed"])
        self.exc = exc
        self.parse_calls = 0
        self.results_calls = 0

    def parse(self, **kwargs: Any) -> Any:
        self.parse_calls += 1
        if self.exc is not None:
            raise self.exc
        return SimpleNamespace(job_id="job-1", status="queued", run_id="run-1")

    def get_status(self, job_id: str) -> Any:
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        return SimpleNamespace(job_id=job_id, status=status, phase=None, progress=None)

    def get_results(self, job_id: str, **kwargs: Any) -> Any:
        self.results_calls += 1
        return SimpleNamespace(
            job_id=job_id,
            status="completed",
            result={},
            documents=[{"page": 1, "text": "offer terms extracted text"}],
            source_map={"monthly_emi": {"page": 1}},
        )


def extraction_json(emi: str, processing: str, addon_label: str, addon: str) -> str:
    return json.dumps(
        {
            "values": {
                "description": "Smartphone Pixel 8 128GB",
                "provider": "Store",
                "cash_price": "33000",
                "monthly_emi": emi,
                "installments": "12",
                "charges": [
                    {"kind": "processing", "label": "Processing fee", "amount": processing,
                     "mandatory": "mandatory", "included_in_emi": False,
                     "source_excerpt": f"Processing fee {processing}"},
                    {"kind": "addon", "label": addon_label, "amount": addon,
                     "mandatory": "unknown", "included_in_emi": False,
                     "source_excerpt": f"{addon_label} {addon}"},
                ],
            },
            "missing_fields": [],
            "ambiguous_fields": [],
        }
    )


def make_app(
    completions: FakeCompletions, doc_ai: FakeDocAi, settings: Settings | None = None
) -> tuple[TestClient, FakeCompletions, FakeDocAi]:
    settings = settings or Settings(sarvam_api_key="test-dummy-key-not-real")
    client = SimpleNamespace(
        chat=SimpleNamespace(completions=completions), doc_ai=doc_ai
    )
    gateway = SarvamGateway(settings, client=client, sleep=lambda _s: None)
    app = create_app(settings=settings, gateway=gateway)
    return TestClient(app), completions, doc_ai


def scenario_app() -> tuple[TestClient, FakeCompletions, FakeDocAi]:
    completions = FakeCompletions(
        [
            extraction_json("2500", "999", "Extended warranty", "1499"),
            extraction_json("2400", "499", "Premium case bundle", "2000"),
        ]
    )
    return make_app(completions, FakeDocAi())


def post_analyze(client: TestClient, submission_id: str = "sub-1") -> Any:
    return client.post(
        "/api/offers/analyze",
        files={
            "file_a": ("offer-a.pdf", b"%PDF-offer-a", "application/pdf"),
            "file_b": ("offer-b.pdf", b"%PDF-offer-b", "application/pdf"),
        },
        data={"submission_id": submission_id},
    )


def test_analyze_end_to_end_mocked() -> None:
    client, completions, doc_ai = scenario_app()
    with client as c:
        response = post_analyze(c)
    assert response.status_code == 200
    body = response.json()
    assert body["offer_a"]["calculation"]["total_payable"] == "32498.00"
    assert body["offer_b"]["calculation"]["total_payable"] == "31299.00"
    assert body["comparison"]["total_difference"] == "1199.00"
    assert body["comparison"]["cheaper_offer"] == "B"
    assert body["offer_a"]["extracted"]["charges"][1]["source_excerpt"] == "Extended warranty 1499"
    assert body["offer_a"]["source_evidence"]["documents"][0]["text"] == "offer terms extracted text"
    # Billable operations for this mocked run: 2 submissions + 2 LLM calls.
    assert doc_ai.parse_calls == 2
    assert len(completions.calls) == 2


def test_duplicate_submission_returns_cached_without_new_calls() -> None:
    client, completions, doc_ai = scenario_app()
    with client as c:
        first = post_analyze(c, "sub-dup")
        second = post_analyze(c, "sub-dup")
    assert first.status_code == 200 and second.status_code == 200
    assert second.json()["offer_a"]["calculation"]["total_payable"] == "32498.00"
    assert doc_ai.parse_calls == 2  # unchanged
    assert len(completions.calls) == 2  # unchanged


def test_recalculate_applies_corrections_without_sarvam_calls() -> None:
    client, completions, doc_ai = scenario_app()
    with client as c:
        body = post_analyze(c).json()
        offer_a = body["offer_a"]["extracted"]
        offer_a["charges"][1]["mandatory"] = "optional"  # user correction
        offer_a["charges"][1]["amount"] = "1499.00"
        response = c.post(
            "/api/offers/recalculate",
            json={"offer_a": offer_a, "offer_b": body["offer_b"]["extracted"]},
        )
    assert response.status_code == 200
    result = response.json()
    assert result["based_on_user_corrections"] is True
    assert result["conditional_savings"][0]["revised_total"] == "30999.00"
    assert result["conditional_savings"][0]["savings_vs_other_offer"] == "300.00"
    assert result["conditional_savings"][0]["additional_cost_vs_other_offer"] == "0.00"
    # Deterministic recalculation only: no new Document AI or LLM calls.
    assert doc_ai.parse_calls == 2
    assert len(completions.calls) == 2


def test_invalid_upload_type_rejected() -> None:
    client, _, _ = scenario_app()
    with client as c:
        response = c.post(
            "/api/offers/analyze",
            files={
                "file_a": ("offer-a.txt", b"hello", "text/plain"),
                "file_b": ("offer-b.pdf", b"%PDF-offer-b", "application/pdf"),
            },
        )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_oversized_upload_rejected() -> None:
    settings = Settings(sarvam_api_key="test-dummy-key-not-real", max_upload_bytes=1024)
    client, _, _ = make_app(FakeCompletions(["{}"]), FakeDocAi(), settings=settings)
    big = b"%PDF-" + b"x" * 5000
    with client as c:
        response = c.post(
            "/api/offers/analyze",
            files={
                "file_a": ("offer-a.pdf", big, "application/pdf"),
                "file_b": ("offer-b.pdf", b"%PDF-offer-b", "application/pdf"),
            },
        )
    assert response.status_code == 422
    assert "maximum size" in response.json()["error"]["message"]


def test_malformed_llm_response_surfaces_as_upstream_error() -> None:
    client, _, _ = make_app(FakeCompletions(["this is not json"]), FakeDocAi())
    with client as c:
        response = post_analyze(c)
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "sarvam_invalid_response"


def test_poll_timeout_is_bounded_and_carries_job_id() -> None:
    settings = Settings(
        sarvam_api_key="test-dummy-key-not-real",
        docai_poll_interval_s=0.1,
        docai_poll_max_attempts=2,
    )
    client, _, doc_ai = make_app(
        FakeCompletions(["{}"]), FakeDocAi(statuses=["processing"]), settings=settings
    )
    with client as c:
        response = post_analyze(c)
    assert response.status_code == 504
    error = response.json()["error"]
    assert error["code"] == "sarvam_poll_timeout"
    assert error["details"]["job_id"] == "job-1"
    assert doc_ai.parse_calls == 1  # submitted once, never resubmitted


def test_insufficient_credits_error_mapping() -> None:
    client, _, _ = make_app(FakeCompletions(["{}"]), FakeDocAi(exc=FakeApiError(402)))
    with client as c:
        response = post_analyze(c)
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "sarvam_credits_exhausted"
