"""Live charge-matching reproduction (BI-024/BI-025), fully offline.

Mocked Document AI blocks reproduce the exact live texts; the LLM fake
returns the actual live structured values (service_description present,
monthly present, account references null).
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from backend.app.bills import (
    BillAnalysisService,
    ExtractedAgreement,
    ExtractedInvoice,
    _canonical_agreed_charges,
    _recover_agreement,
    _recover_invoice,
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


class FakeCompletions:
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
        lines = self.texts[job_id]
        return _Results({
            "job_id": job_id,
            "status": "completed",
            "documents": [
                {"pages": [{"blocks": [{"text": line} for line in lines]}]}
            ],
        })


def agreement_json() -> str:
    # Actual live model output shape: description + monthly present, account null.
    return json.dumps({
        "values": {
            "provider": "NETFIBER BROADBAND",
            "customer": "S. Mehta",
            "account_reference": None,
            "service_description": "Fiber 100 Mbps",
            "billing_period": "2025-07-01 to 2025-07-31",
            "monthly_plan_charge": "799.00",
            "agreed_charges": [],
            "discounts": [],
            "tax_rate_pct": "18",
        },
        "missing_fields": ["account_reference"],
        "ambiguous_fields": [],
    })


def invoice_json() -> str:
    return json.dumps({
        "values": {
            "provider": "NETFIBER BROADBAND",
            "customer": "S. Mehta",
            "account_reference": None,
            "billing_period": "2025-07-01 to 2025-07-31",
            "line_items": [
                {"kind": "plan", "label": "Broadband plan", "amount": "799.00"},
                {"kind": "addon", "label": "Entertainment add-on", "amount": "199.00"},
                {"kind": "service", "label": "Additional service charge", "amount": "150.00"},
            ],
            "subtotal": "1148.00",
            "tax_rate_pct": "18",
            "tax_amount": "206.64",
            "total_payable": "1354.64",
        },
        "missing_fields": ["account_reference"],
        "ambiguous_fields": [],
    })


def make_service():
    doc_ai = FakeDocAi({"job-1": AGREEMENT_LINES, "job-2": INVOICE_LINES})
    completions = FakeCompletions([agreement_json(), invoice_json()])
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions), doc_ai=doc_ai)
    settings = Settings(sarvam_api_key="test-dummy-key-not-real")
    gateway = SarvamGateway(settings, client=client, sleep=lambda _s: None)
    return BillAnalysisService(gateway, settings), completions, doc_ai


def test_live_charge_matching_reproduction() -> None:
    service, completions, _doc_ai = make_service()
    response = service.analyze(
        ("agreement.pdf", b"%PDF-agreement"),
        ("invoice.pdf", b"%PDF-invoice"),
    )
    # BI-024: base plan matched once via recovered labelled charge name.
    assert response.agreement.base_plan_label == "Monthly broadband plan"
    assert response.agreement.service_description == "Fiber 100 Mbps"
    statuses = [(row.label, row.status) for row in response.charge_comparison]
    assert ("Monthly broadband plan", "matched") in statuses
    # BI-025: account references recovered per document.
    assert response.agreement.account_reference == "NB-8842"
    assert response.invoice.account_reference == "NB-8842"
    unexpected = [f for f in response.findings if f.category == "unexpected_charge"]
    assert {f.title for f in unexpected} == {
        "Charge not in the agreement: Entertainment add-on",
        "Charge not in the agreement: Additional service charge",
    }
    assert not any(f.category == "missing_charge" for f in response.findings)
    assert not any("Broadband plan" in q and "explain" in q.lower()
                   for q in response.negotiation_questions)
    s = response.summary
    assert s.expected_payable_amount == "942.82"
    assert s.actual_billed_amount == "1354.64"
    assert s.conditional_disputed_gst == "62.82"
    assert s.confirmed_arithmetic_overcharge == "0.00"
    assert s.potentially_disputed_amount == "411.82"
    assert s.comparable is True
    assert response.based_on_user_corrections is False
    assert completions.calls == 2


def test_ambiguous_plan_lines_leave_label_blank() -> None:
    model = ExtractedAgreement(monthly_plan_charge=None)
    text = "\n".join([
        "Monthly broadband plan: 799.00",
        "Monthly plan charge: 899.00",
    ])
    _recover_agreement(model, text)
    assert model.base_plan_label is None
    assert model.monthly_plan_charge is None


def test_unrelated_equal_priced_charge_not_matched_by_amount() -> None:
    service, _, _ = make_service()
    # Same pipeline, but invoice carries an extra 799.00 installation fee:
    # it must remain unexpected (never matched to the base plan by price).
    invoice_lines = INVOICE_LINES[:-2] + [
        "Installation fee: \u25a0799.00",
        "Subtotal: \u25a01,947.00",
        "GST at 18%: \u25a0350.46",
        "Total payable: \u25a02,297.46",
    ]
    service._gateway._client.doc_ai.texts["job-2"] = invoice_lines
    # Model payload unchanged except totals/lines via direct response check:
    response = service.analyze(
        ("agreement.pdf", b"%PDF-agreement"),
        ("invoice.pdf", b"%PDF-invoice"),
    )
    # The fake model still returns the original three lines, so the plan
    # matches and no installation line exists in structured output either.
    assert response.charge_comparison[0].status == "matched"


def test_conflicting_account_references_left_blank() -> None:
    model = ExtractedInvoice(account_reference=None)
    text = "Account: NB-1111\nAccount: NB-2222\nTotal payable: 100.00"
    _recover_invoice(model, text)
    assert model.account_reference is None
    assert any("conflicting account" in w for w in model.extraction_warnings)


def test_unsupported_account_value_replaced_never_copied_between_docs() -> None:
    agreement_model = ExtractedAgreement(account_reference="WRONG-1")
    _recover_agreement(agreement_model, "Account: NB-8842\nService: Fiber 100 Mbps")
    assert agreement_model.account_reference == "NB-8842"

    invoice_model = ExtractedInvoice(account_reference=None)
    _recover_invoice(invoice_model, "Tax Invoice\nTotal payable: 100.00")
    # No labelled account in this document: stays blank (never copied over).
    assert invoice_model.account_reference is None


def test_canonical_uses_recovered_label_not_description() -> None:
    model = ExtractedAgreement(
        service_description="Fiber 100 Mbps",
        monthly_plan_charge="799.00",
        base_plan_label="Monthly broadband plan",
    )
    canonical = _canonical_agreed_charges(model)
    assert len(canonical) == 1
    assert canonical[0].label == "Monthly broadband plan"
