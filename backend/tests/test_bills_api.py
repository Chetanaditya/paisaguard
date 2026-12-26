"""Mocked Bill Intelligence API tests. Zero live Sarvam calls (conftest guards)."""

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
    """Extraction payloads queued by call order: agreement first, invoice second."""

    def __init__(self, contents: list[str]) -> None:
        self.contents = list(contents)
        self.calls: list[dict[str, Any]] = []

    def __call__(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        content = self.contents.pop(0) if len(self.contents) > 1 else self.contents[0]
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


class FakeDocAi:
    def __init__(self, exc: Exception | None = None) -> None:
        self.exc = exc
        self.parse_calls = 0

    def parse(self, **kwargs: Any) -> Any:
        self.parse_calls += 1
        if self.exc is not None:
            raise self.exc
        return SimpleNamespace(job_id="job-1", status="queued", run_id="run-1")

    def get_status(self, job_id: str) -> Any:
        return SimpleNamespace(job_id=job_id, status="completed", phase=None, progress=None)

    def get_results(self, job_id: str, **kwargs: Any) -> Any:
        assert kwargs.get("include") is None  # OI-004 regression guard
        return SimpleNamespace(
            job_id=job_id,
            status="completed",
            documents=[{"pages": [{"blocks": [{"text": "extracted document text"}]}]}],
        )


def agreement_json() -> str:
    return json.dumps({
        "values": {
            "provider": "NetFiber Broadband",
            "customer": "S. Mehta",
            "account_reference": "ACC-1001",
            "service_description": "Fiber 100 Mbps",
            "billing_period": "2025-07",
            "validity": "2025-01-01 to 2025-12-31",
            "monthly_plan_charge": "799",
            "agreed_charges": [
                {"kind": "plan", "label": "Fiber 100 Mbps plan", "amount": "799",
                 "source_excerpt": "Monthly plan 799"}
            ],
            "discounts": [],
            "tax_rate_pct": "18",
        },
        "missing_fields": [],
        "ambiguous_fields": [],
    })


def invoice_json() -> str:
    return json.dumps({
        "values": {
            "provider": "NetFiber Broadband",
            "customer": "S. Mehta",
            "account_reference": "ACC-1001",
            "billing_period": "2025-07-01 to 2025-07-31",
            "line_items": [
                {"kind": "plan", "label": "Fiber 100 Mbps plan", "amount": "799",
                 "source_excerpt": "Plan 799"},
                {"kind": "addon", "label": "Entertainment add-on", "amount": "199",
                 "source_excerpt": "Entertainment 199"},
                {"kind": "service", "label": "Additional service charge", "amount": "150",
                 "source_excerpt": "Service 150"},
            ],
            "subtotal": "1148",
            "tax_rate_pct": "18",
            "tax_amount": "206.64",
            "total_payable": "1354.64",
        },
        "missing_fields": [],
        "ambiguous_fields": [],
    })


def make_client(doc_ai: FakeDocAi | None = None) -> tuple[TestClient, FakeCompletions, FakeDocAi]:
    settings = Settings(sarvam_api_key="test-dummy-key-not-real")
    completions = FakeCompletions([agreement_json(), invoice_json()])
    doc_ai = doc_ai or FakeDocAi()
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions), doc_ai=doc_ai)
    gateway = SarvamGateway(settings, client=client, sleep=lambda _s: None)
    app = create_app(settings=settings, gateway=gateway)
    return TestClient(app), completions, doc_ai


def post_analyze(client: TestClient, submission_id: str = "bill-sub-1", **extra: Any) -> Any:
    data: dict[str, Any] = {"submission_id": submission_id}
    data.update(extra)
    return client.post(
        "/api/bills/analyze",
        files={
            "agreement_file": ("agreement.pdf", b"%PDF-agreement", "application/pdf"),
            "invoice_file": ("invoice.pdf", b"%PDF-invoice", "application/pdf"),
        },
        data=data,
    )


def test_analyze_end_to_end_mocked() -> None:
    client, completions, doc_ai = make_client()
    with client as c:
        response = post_analyze(c)
    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["actual_billed_amount"] == "1354.64"
    assert body["summary"]["expected_payable_amount"] == "942.82"
    assert body["summary"]["potentially_disputed_amount"] == "411.82"
    assert body["summary"]["confirmed_arithmetic_overcharge"] == "0.00"
    assert doc_ai.parse_calls == 2
    assert len(completions.calls) == 2
    assert "411.82" in body["dispute_message"]


def test_duplicate_submission_returns_cached() -> None:
    client, completions, doc_ai = make_client()
    with client as c:
        first = post_analyze(c, "bill-dup")
        second = post_analyze(c, "bill-dup")
    assert first.status_code == second.status_code == 200
    assert doc_ai.parse_calls == 2
    assert len(completions.calls) == 2


def test_resume_job_a_does_not_resubmit_agreement() -> None:
    client, _, doc_ai = make_client()
    with client as c:
        response = post_analyze(c, job_a="job-existing-1")
    assert response.status_code == 200
    assert doc_ai.parse_calls == 1  # invoice only; agreement resumed


def test_recalculate_corrections_without_ai_calls() -> None:
    client, completions, doc_ai = make_client()
    with client as c:
        body = post_analyze(c).json()
        inv = body["invoice"]
        inv["line_items"][1]["amount"] = "149"  # user corrects add-on amount
        inv["subtotal"] = "1098"
        inv["tax_amount"] = "197.64"
        inv["total_payable"] = "1295.64"
        response = c.post(
            "/api/bills/recalculate",
            json={
                "agreement": body["agreement"],
                "invoice": inv,
                "source_evidence_a": body["agreement_evidence"],
                "source_evidence_b": body["invoice_evidence"],
            },
        )
    assert response.status_code == 200
    result = response.json()
    assert result["based_on_user_corrections"] is True
    assert result["summary"]["potentially_disputed_amount"] == "352.82"
    assert result["agreement_evidence"] == body["agreement_evidence"]
    assert doc_ai.parse_calls == 2 and len(completions.calls) == 2
    kinds = {f["kind"] for f in result["findings"]}
    assert "verified" not in kinds


def test_invalid_upload_rejected() -> None:
    client, _, _ = make_client()
    with client as c:
        response = c.post(
            "/api/bills/analyze",
            files={
                "agreement_file": ("agreement.txt", b"hello", "text/plain"),
                "invoice_file": ("invoice.pdf", b"%PDF-invoice", "application/pdf"),
            },
        )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_insufficient_credits_error_mapping() -> None:
    client, _, _ = make_client(doc_ai=FakeDocAi(exc=FakeApiError(402)))
    with client as c:
        response = post_analyze(c)
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "sarvam_credits_exhausted"
