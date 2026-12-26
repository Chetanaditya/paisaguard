"""Live-failure reproduction (BI-019..BI-023), fully offline.

Document AI blocks reproduce the exact live text (including the corrupted
currency glyph) and the LLM fake returns the actual incorrect null/wrong
values observed live. Deterministic recovery must repair provider, monthly
plan, GST rate and billing period from source text; evidence must be
sanitized; stale pre-fix extraction cache entries must never be reused.
"""

from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace
from typing import Any

from backend.app.bills import (
    BillAnalysisService,
    ExtractedAgreement,
    _gst_candidates,
    _recover_agreement,
    _recover_monthly_plan,
    _recover_provider,
)
from backend.app.config import Settings
from backend.app.sarvam_client import SarvamGateway

AGREEMENT_LINES = [
    "NETFIBER BROADBAND",
    "Service Agreement",
    "Customer: S. Mehta",
    "Account: NB-8842",
    "Service: Fiber 100 Mbps",
    "Billing period: 2025-07-01 to 2025-07-31",
    "Monthly broadband plan: \u25a0799.00 (excluding GST)",
    "GST: 18%",
    "Entertainment add-on: Not included in this agreement",
    "Additional paid services require prior customer approval.",
    "Expected monthly payable: \u25a0942.82",
]

INVOICE_LINES = [
    "NETFIBER BROADBAND",
    "Tax Invoice",
    "Date: 2025-07-01",
    "Customer: S. Mehta",
    "Account: NB-8842",
    "Billing period: 2025-07-01 to 2025-07-31",
    "Broadband plan: \u25a0799.00",
    "Entertainment add-on: \u25a0199.00",
    "Additional service charge: \u25a0150.00",
    "Subtotal: \u25a01,148.00",
    "GST at 18%: \u25a0206.64",
    "Total payable: \u25a01,354.64",
]

AGREEMENT_BYTES = b"%PDF-agreement-bytes"
INVOICE_BYTES = b"%PDF-invoice-bytes"


class FakeCompletions:
    """Returns the actual incorrect live model values, in order."""

    def __init__(self, contents: list[str]) -> None:
        self.contents = list(contents)
        self.calls = 0

    def __call__(self, **kwargs: Any) -> Any:
        self.calls += 1
        content = self.contents.pop(0) if len(self.contents) > 1 else self.contents[0]
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


class _Results:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def model_dump(self, mode: str = "json") -> dict:
        return self._payload


class FakeDocAi:
    def __init__(self, texts_by_job: dict[str, list[str]]) -> None:
        self.texts = texts_by_job
        self.parse_calls = 0
        self._seq = 0

    def parse(self, **kwargs: Any) -> Any:
        self.parse_calls += 1
        self._seq += 1
        return SimpleNamespace(job_id=f"job-{self._seq}", status="queued", run_id="run-1")

    def get_status(self, job_id: str) -> Any:
        return SimpleNamespace(job_id=job_id, status="completed", phase=None, progress=None)

    def get_results(self, job_id: str, **kwargs: Any) -> Any:
        assert kwargs.get("include") is None  # BI-004/OI-004 guard
        lines = self.texts[job_id]
        return _Results(
            {
                "job_id": job_id,
                "status": "completed",
                "type": "digitise",
                "source_file": (
                    f"https://s3.example.com/docs/{job_id}.pdf"
                    "?X-Amz-Signature=SECRETTOKEN&X-Amz-Expires=300"
                ),
                "access_token": "tok-secret-123",
                "documents": [
                    {
                        "pages": [
                            {
                                "blocks": [
                                    {"text": line, "bbox": [0, 0, 10, 10]} for line in lines
                                ]
                            }
                        ]
                    }
                ],
            }
        )


def wrong_agreement_json() -> str:
    return json.dumps({
        "values": {
            "provider": None,
            "customer": "S. Mehta",
            "account_reference": "NB-8842",
            "service_description": "Fiber 100 Mbps",
            "billing_period": "2025-07-01 to 2025-07-31",
            "monthly_plan_charge": None,
            "agreed_charges": [],
            "discounts": [],
            "tax_rate_pct": None,
        },
        "missing_fields": ["provider", "monthly_plan_charge", "tax_rate_pct"],
        "ambiguous_fields": [],
    })


def wrong_invoice_json() -> str:
    return json.dumps({
        "values": {
            "provider": None,
            "customer": "S. Mehta",
            "account_reference": "NB-8842",
            "billing_period": "2020-07-01 to 2025-07-01",
            "line_items": [
                {"kind": "plan", "label": "Broadband plan", "amount": "799.00"},
                {"kind": "addon", "label": "Entertainment add-on", "amount": "199.00"},
                {"kind": "service", "label": "Additional service charge", "amount": "150.00"},
            ],
            "subtotal": "1148.00",
            "tax_rate_pct": None,
            "tax_amount": "206.64",
            "total_payable": "1354.64",
        },
        "missing_fields": ["provider", "tax_rate_pct"],
        "ambiguous_fields": [],
    })


def make_service(texts_by_job: dict[str, list[str]] | None = None):
    texts = texts_by_job or {"job-1": AGREEMENT_LINES, "job-2": INVOICE_LINES}
    doc_ai = FakeDocAi(texts)
    completions = FakeCompletions([wrong_agreement_json(), wrong_invoice_json()])
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions), doc_ai=doc_ai)
    settings = Settings(sarvam_api_key="test-dummy-key-not-real")
    gateway = SarvamGateway(settings, client=client, sleep=lambda _s: None)
    return BillAnalysisService(gateway, settings), completions, doc_ai


def test_live_failure_reproduction_repaired_by_recovery() -> None:
    service, completions, doc_ai = make_service()
    response = service.analyze(
        ("agreement.pdf", AGREEMENT_BYTES),
        ("invoice.pdf", INVOICE_BYTES),
    )
    assert response.agreement.provider == "NETFIBER BROADBAND"
    assert response.invoice.provider == "NETFIBER BROADBAND"
    assert response.agreement.monthly_plan_charge == "799.00"
    assert response.agreement.tax_rate_pct == "18"
    assert response.invoice.tax_rate_pct == "18"
    assert response.invoice.billing_period == "2025-07-01 to 2025-07-31"
    s = response.summary
    assert s.expected_subtotal == "799.00"
    assert s.expected_tax == "143.82"
    assert s.expected_payable_amount == "942.82"
    assert s.actual_billed_amount == "1354.64"
    assert s.conditional_disputed_gst == "62.82"
    assert s.confirmed_arithmetic_overcharge == "0.00"
    assert s.potentially_disputed_amount == "411.82"
    assert s.comparable is True
    assert response.based_on_user_corrections is False
    assert completions.calls == 2  # no additional LLM calls for recovery
    assert doc_ai.parse_calls == 2


def test_evidence_sanitized_presigned_urls_and_tokens_removed() -> None:
    service, _, _ = make_service()
    response = service.analyze(
        ("agreement.pdf", AGREEMENT_BYTES),
        ("invoice.pdf", INVOICE_BYTES),
    )
    for evidence, job_id in (
        (response.agreement_evidence, "job-1"),
        (response.invoice_evidence, "job-2"),
    ):
        assert evidence is not None
        blob = json.dumps(evidence)
        assert "X-Amz" not in blob
        assert "Signature" not in blob
        assert "SECRETTOKEN" not in blob
        assert "tok-secret-123" not in blob
        assert evidence["source_file"] == f"{job_id}.pdf"
        assert evidence["access_token"] == "[redacted]"
        # Original text and coordinates preserved verbatim.
        blocks = evidence["documents"][0]["pages"][0]["blocks"]
        assert blocks[0]["text"] == "NETFIBER BROADBAND"
        assert blocks[0]["bbox"] == [0, 0, 10, 10]


def test_stale_prefixed_extraction_cache_never_reused_but_jobs_reusable() -> None:
    service, completions, doc_ai = make_service(
        {"job-seeded-a": AGREEMENT_LINES, "job-seeded-b": INVOICE_LINES}
    )
    # Seed stale pre-fix extraction entries under the OLD plain-digest keys.
    bad_dump = ExtractedAgreement().model_dump(mode="json")
    service._extracted_by_hash[hashlib.sha256(AGREEMENT_BYTES).hexdigest()] = (bad_dump, None)
    service._extracted_by_hash[hashlib.sha256(INVOICE_BYTES).hexdigest()] = (bad_dump, None)
    # Seed Document AI job cache (keyed by content hash, unchanged by design).
    service._job_by_hash[hashlib.sha256(AGREEMENT_BYTES).hexdigest()] = "job-seeded-a"
    service._job_by_hash[hashlib.sha256(INVOICE_BYTES).hexdigest()] = "job-seeded-b"

    response = service.analyze(
        ("agreement.pdf", AGREEMENT_BYTES),
        ("invoice.pdf", INVOICE_BYTES),
    )
    # Fresh LLM extraction ran (stale entries ignored)...
    assert completions.calls == 2
    # ...but no document was resubmitted to Document AI (jobs resumed).
    assert doc_ai.parse_calls == 0
    assert response.summary.potentially_disputed_amount == "411.82"


def test_conflicting_monthly_amounts_left_blank() -> None:
    warnings: list[str] = []
    text = "Monthly broadband plan: 799.00\nMonthly plan charge: 899.00\nGST: 18%"
    assert _recover_monthly_plan(None, text, warnings) is None
    assert any("conflicting" in w for w in warnings)


def test_multiple_gst_rates_left_blank() -> None:
    text = "Plan: 799.00\nGST: 18%\nGST (special category): 28%"
    model = ExtractedAgreement(tax_rate_pct=None)
    _recover_agreement(model, text)
    assert model.tax_rate_pct is None


def test_cgst_sgst_combined_rate_recovered() -> None:
    text = "NETFIBER BROADBAND\nTax Invoice\nCGST 9%: 89.91\nSGST 9%: 89.91"
    assert _gst_candidates(text) == {18}
    assert _recover_provider(text) == "NETFIBER BROADBAND"


def test_ambiguous_provider_heading_not_recovered() -> None:
    text = "SYNTHETIC TEST DOCUMENT\nInvoice\nCustomer: S. Mehta\nTotal: 942.82"
    assert _recover_provider(text) is None


def test_no_gst_in_text_never_invents_rate() -> None:
    model = ExtractedAgreement(tax_rate_pct=None)
    _recover_agreement(model, "NETFIBER BROADBAND\nService Agreement\nPlan: 799.00")
    assert model.tax_rate_pct is None
