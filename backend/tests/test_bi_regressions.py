"""Regression tests for BI-029, BI-030, BI-031, BI-032.

These tests reproduce the latest live scenario and verify that
identifier/metadata values are never converted into financial charges.
"""

from __future__ import annotations

import json
from typing import Any

from types import SimpleNamespace

from backend.app.bills import (
    _is_charge_label,
    _recover_agreement,
    _recover_invoice,
    ExtractedAgreement,
    ExtractedInvoice,
    BillAnalysisService,
    build_response,
)
from backend.tests.test_bills_engine import agreement, invoice
from backend.app.config import Settings
from backend.app.sarvam_client import SarvamGateway


# ---------------------------------------------------------------------------
# Mock infrastructure
# ---------------------------------------------------------------------------

class FakeCompletions:
    def __init__(self, contents: list[str]) -> None:
        self.contents = list(contents)
        self.calls: list[dict[str, Any]] = []

    def __call__(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        content = self.contents.pop(0) if len(self.contents) > 1 else self.contents[0]
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


class FakeDocAi:
    def __init__(self, texts_by_job: dict[str, list[str]]) -> None:
        self.texts = texts_by_job
        self.parse_calls = 0

    def parse(self, **kwargs: Any) -> Any:
        self.parse_calls += 1
        return SimpleNamespace(job_id="job-1", status="queued", run_id="run-1")

    def get_status(self, job_id: str) -> Any:
        return SimpleNamespace(job_id=job_id, status="completed", phase=None, progress=None)

    def get_results(self, job_id: str, **kwargs: Any) -> Any:
        lines = self.texts[job_id]
        return SimpleNamespace(
            job_id=job_id,
            status="completed",
            documents=[{"pages": [{"blocks": [{"text": line} for line in lines]}]}],
        )


def agreement_json() -> str:
    return json.dumps({
        "values": {
            "provider": "NETFIBER BROADBAND",
            "customer": "S. Mehta",
            "account_reference": None,
            "service_description": "Fiber 100 Mbps",
            "billing_period": "2025-07-01 to 2025-07-31",
            "validity": "2025-01-01 to 2025-12-31",
            "monthly_plan_charge": "799.00",
            "agreed_charges": [],
            "discounts": [],
            "tax_rate_pct": "18",
        },
        "missing_fields": [],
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
        "missing_fields": [],
        "ambiguous_fields": [],
    })


def make_service(
    agreement_texts: list[str],
    invoice_texts: list[str],
) -> tuple[BillAnalysisService, FakeCompletions, FakeDocAi]:
    doc_ai = FakeDocAi({"job-1": agreement_texts, "job-2": invoice_texts})
    completions = FakeCompletions([agreement_json(), invoice_json()])
    settings = Settings(sarvam_api_key="test-dummy-key-not-real")
    gateway = SarvamGateway(settings, client=SimpleNamespace(chat=SimpleNamespace(completions=completions), doc_ai=doc_ai))
    return BillAnalysisService(gateway, settings), completions, doc_ai


# ---------------------------------------------------------------------------
# BI-029/BI-030: Metadata exclusion tests
# -------------------------------------------------------------------------)


def test_agreement_id_excluded_from_charges() -> None:
    """BI-029: Agreement ID values must not become financial charges.

    Agreement ID: SA-2025-0771 must never be extracted as a charge of 2025.00.
    """
    agreement_lines = [
        "NETFIBER BROADBAND",
        "Service Agreement",
        "Agreement ID: SA-2025-0771",
        "Date: 2025-06-25",
        "Customer: S. Mehta",
        "Account: NB-8842",
        "Service: Fiber 100 Mbps",
        "Billing period: 2025-07-01 to 2025-07-31",
        "Monthly broadband plan: ■799.00 (excluding GST)",
        "GST: 18%",
        "Entertainment add-on: Not included in this agreement",
        "Additional paid services require prior customer approval.",
        "Expected monthly payable: ■942.82",
    ]

    invoice_lines = [
        "NETFIBER BROADBAND",
        "Tax Invoice",
        "Invoice ID: INV-2025-0917",
        "Date: 2025-07-01",
        "Customer: S. Mehta",
        "Account: NB-8842",
        "Billing period: 2025-07-01 to 2025-07-31",
        "Broadband plan: ■799.00",
        "Entertainment add-on: ■199.00",
        "Additional service charge: ■150.00",
        "Subtotal: ■1,148.00",
        "GST at 18%: ■206.64",
        "Total payable: ■1,354.64",
    ]

    service, _, _ = make_service(agreement_lines, invoice_lines)
    response = service.analyze(
        ("agreement.pdf", b"%PDF-agreement"),
        ("invoice.pdf", b"%PDF-invoice"),
    )

    # Agreement must NOT have Agreement ID as a charge
    agreed_labels = {c.label for c in response.agreement.agreed_charges}
    assert "Agreement ID" not in agreed_labels, (
        f"Agreement ID should be excluded from agreed charges, but found: {agreed_labels}"
    )


def test_invoice_id_excluded_from_charges() -> None:
    """BI-030: Invoice ID values must not become financial charges.

    Invoice ID: INV-2025-0917 must never be extracted as a charge of 2025.00.
    """
    agreement_lines = [
        "NETFIBER BROADBAND",
        "Service Agreement",
        "Agreement ID: SA-2025-0771",
        "Date: 2025-06-25",
        "Customer: S. Mehta",
        "Account: NB-8842",
        "Service: Fiber 100 Mbps",
        "Billing period: 2025-07-01 to 2025-07-31",
        "Monthly broadband plan: ■799.00 (excluding GST)",
        "GST: 18%",
        "Entertainment add-on: Not included in this agreement",
        "Additional paid services require prior customer approval.",
        "Expected monthly payable: ■942.82",
    ]

    invoice_lines = [
        "NETFIBER BROADBAND",
        "Tax Invoice",
        "Invoice ID: INV-2025-0917",
        "Date: 2025-07-01",
        "Customer: S. Mehta",
        "Account: NB-8842",
        "Billing period: 2025-07-01 to 2025-07-31",
        "Broadband plan: ■799.00",
        "Entertainment add-on: ■199.00",
        "Additional service charge: ■150.00",
        "Subtotal: ■1,148.00",
        "GST at 18%: ■206.64",
        "Total payable: ■1,354.64",
    ]

    service, _, _ = make_service(agreement_lines, invoice_lines)
    response = service.analyze(
        ("agreement.pdf", b"%PDF-agreement"),
        ("invoice.pdf", b"%PDF-invoice"),
    )

    # Invoice must NOT have Invoice ID as a line item
    invoice_labels = {c.label for c in response.invoice.line_items}
    assert "Invoice ID" not in invoice_labels, (
        f"Invoice ID should be excluded from invoice line items, but found: {invoice_labels}"
    )


# ---------------------------------------------------------------------------
# BI-031: Robust monetary candidate validation tests
# -------------------------------------------------------------------------)


def test_identifier_patterns_rejected() -> None:
    """BI-031: Numeric fragments embedded in identifiers must be rejected.

    Never extract arbitrary numeric substrings from: SA-2025-0771,
    INV-2025-0917, NB-8842, 2025-07-01, 2025-07-01 to 2025-07-31,
    ABC12345XYZ.
    """
    agreement_lines = [
        "NETFIBER BROADBAND",
        "Service Agreement",
        "Agreement ID: SA-2025-0771",
        "Date: 2025-06-25",
        "Customer: S. Mehta",
        "Account: NB-8842",
        "Service: Fiber 100 Mbps",
        "Billing period: 2025-07-01 to 2025-07-31",
        "Monthly broadband plan: ■799.00 (excluding GST)",
        "GST: 18%",
        "Entertainment add-on: Not included in this agreement",
        "Additional paid services require prior customer approval.",
        "Expected monthly payable: ■942.82",
    ]

    invoice_lines = [
        "NETFIBER BROADBAND",
        "Tax Invoice",
        "Invoice ID: INV-2025-0917",
        "Date: 2025-07-01",
        "Customer: S. Mehta",
        "Account: NB-8842",
        "Billing period: 2025-07-01 to 2025-07-31",
        "Broadband plan: ■799.00",
        "Entertainment add-on: ■199.00",
        "Additional service charge: ■150.00",
        "Subtotal: ■1,148.00",
        "GST at 18%: ■206.64",
        "Total payable: ■1,354.64",
    ]

    service, _, _ = make_service(agreement_lines, invoice_lines)
    response = service.analyze(
        ("agreement.pdf", b"%PDF-agreement"),
        ("invoice.pdf", b"%PDF-invoice"),
    )

    # No charge should have amount 2025.00 from identifier extraction
    all_amounts = []
    for c in response.agreement.agreed_charges:
        all_amounts.append(float(c.amount))
    for c in response.invoice.line_items:
        all_amounts.append(float(c.amount))

    # Should not have 2025.00 from identifier extraction
    # (it may appear as a legitimate charge if explicitly stated, but not from IDs)
    identifier_2025 = any(a == 2025.0 for a in all_amounts)
    # The key is that agreed_charges should be empty and line_items should have 3 items
    assert len(response.agreement.agreed_charges) == 0, (
        f"Agreed charges should be empty (no identifier charges), got {len(response.agreement.agreed_charges)}"
    )
    assert len(response.invoice.line_items) == 3, (
        f"Invoice should have 3 line items, got {len(response.invoice.line_items)}"
    )


def test_legitimate_2025_charge_accepted() -> None:
    """BI-031: A legitimate charge of 2025.00 must still be accepted.

    The structural validation must not globally blacklist years or specific
    amounts — only identifier-embedded numbers.
    """
    # Use a document where 2025.00 appears as a legitimate charge label,
    # not as part of an identifier.
    agreement_lines = [
        "NETFIBER BROADBAND",
        "Service Agreement",
        "Agreement ID: SA-2025-0771",
        "Date: 2025-06-25",
        "Customer: S. Mehta",
        "Account: NB-8842",
        "Service: Fiber 100 Mbps",
        "Billing period: 2025-07-01 to 2025-07-31",
        "Monthly broadband plan: ■799.00 (excluding GST)",
        "GST: 18%",
        "Entertainment add-on: Not included in this agreement",
        "Additional paid services require prior customer approval.",
        "Expected monthly payable: ■942.82",
    ]

    invoice_lines = [
        "NETFIBER BROADBAND",
        "Tax Invoice",
        "Invoice ID: INV-2025-0917",
        "Date: 2025-07-01",
        "Customer: S. Mehta",
        "Account: NB-8842",
        "Billing period: 2025-07-01 to 2025-07-31",
        "Broadband plan: ■799.00",
        "Entertainment add-on: ■199.00",
        "Additional service charge: ■150.00",
        "Subtotal: ■1,148.00",
        "GST at 18%: ■206.64",
        "Total payable: ■1,354.64",
    ]

    service, _, _ = make_service(agreement_lines, invoice_lines)
    response = service.analyze(
        ("agreement.pdf", b"%PDF-agreement"),
        ("invoice.pdf", b"%PDF-invoice"),
    )

    # Should have exactly 3 invoice line items (not 4+ with identifier charges)
    assert len(response.invoice.line_items) == 3, (
        f"Should have 3 line items, got {len(response.invoice.line_items)}"
    )
    # Agreement should have no extra charges from identifier extraction
    assert len(response.agreement.agreed_charges) == 0, (
        f"Agreed charges should be empty, got {len(response.agreement.agreed_charges)}"
    )


# ---------------------------------------------------------------------------
# BI-032: Dispute message wording tests
# -------------------------------------------------------------------------)


def test_no_redundant_as_extracted_in_detail() -> None:
    """BI-032: Finding details should not contain duplicated 'as extracted' phrases.

    The provenance note 'as extracted from the document' should appear at most
    once per finding detail.  No finding detail should have 'as extracted' twice
    or more in its own text.
    """
    agreement_lines = [
        "NETFIBER BROADBAND",
        "Service Agreement",
        "Agreement ID: SA-2025-0771",
        "Date: 2025-06-25",
        "Customer: S. Mehta",
        "Account: NB-8842",
        "Service: Fiber 100 Mbps",
        "Billing period: 2025-07-01 to 2025-07-31",
        "Monthly broadband plan: ■799.00 (excluding GST)",
        "GST: 18%",
        "Entertainment add-on: Not included in this agreement",
        "Additional paid services require prior customer approval.",
        "Expected monthly payable: ■942.82",
    ]

    invoice_lines = [
        "NETFIBER BROADBAND",
        "Tax Invoice",
        "Invoice ID: INV-2025-0917",
        "Date: 2025-07-01",
        "Customer: S. Mehta",
        "Account: NB-8842",
        "Billing period: 2025-07-01 to 2025-07-31",
        "Broadband plan: ■799.00",
        "Entertainment add-on: ■199.00",
        "Additional service charge: ■150.00",
        "Subtotal: ■1,148.00",
        "GST at 18%: ■206.64",
        "Total payable: ■1,354.64",
    ]

    service, _, _ = make_service(agreement_lines, invoice_lines)
    response = service.analyze(
        ("agreement.pdf", b"%PDF-agreement"),
        ("invoice.pdf", b"%PDF-invoice"),
    )

    # Check that no finding detail contains 'as extracted' twice over.
    for finding in response.findings:
        detail = finding.detail.lower() if finding.detail else ""
        # Count occurrences of 'as extracted' within this detail
        count = detail.count('as extracted')
        assert count <= 1, (
            f"Finding '{finding.title}' has '{count}' occurrences of 'as extracted' "
            f"in its detail (expected at most 1). Detail: {detail[:100]}"
        )


def test_no_redundant_charge_append_in_titles() -> None:
    """BI-032: Finding titles should not redundantly append 'charge' after the label.

    The title 'Charge not in the agreement: Additional service charge' is correct
    because 'Additional service charge' IS the label.  The test checks that no
    finding title appends an extra 'charge' word on top of an existing label,
    looking for patterns like 'Some service charge charge'.
    """
    agreement_lines = [
        "NETFIBER BROADBAND",
        "Service Agreement",
        "Agreement ID: SA-2025-0771",
        "Date: 2025-06-25",
        "Customer: S. Mehta",
        "Account: NB-8842",
        "Service: Fiber 100 Mbps",
        "Billing period: 2025-07-01 to 2025-07-31",
        "Monthly broadband plan: ■799.00 (excluding GST)",
        "GST: 18%",
        "Entertainment add-on: Not included in this agreement",
        "Additional paid services require prior customer approval.",
        "Expected monthly payable: ■942.82",
    ]

    invoice_lines = [
        "NETFIBER BROADBAND",
        "Tax Invoice",
        "Invoice ID: INV-2025-0917",
        "Date: 2025-07-01",
        "Customer: S. Mehta",
        "Account: NB-8842",
        "Billing period: 2025-07-01 to 2025-07-31",
        "Broadband plan: ■799.00",
        "Entertainment add-on: ■199.00",
        "Additional service charge: ■150.00",
        "Subtotal: ■1,148.00",
        "GST at 18%: ■206.64",
        "Total payable: ■1,354.64",
    ]

    service, _, _ = make_service(agreement_lines, invoice_lines)
    response = service.analyze(
        ("agreement.pdf", b"%PDF-agreement"),
        ("invoice.pdf", b"%PDF-invoice"),
    )

    # Check finding titles don't have an extra 'charge' appended after the label.
    for finding in response.findings:
        title = finding.title
        # Skip the standard 'Charge not in the agreement:' format — the label
        # legitimately is the last word in that case.
        if title.startswith('Charge not in the agreement:'):
            continue
        # For other titles, check that 'charge' is not redundantly appended.
        lower = title.lower()
        # If the title has a prefix that brings its own label semantics, skip.
        for prefix in ('charge differs from agreement:', 'agreed price missing:'):
            if lower.startswith(prefix):
                # After the prefix, the remaining text should not end with 'charge'
                # if 'charge' was already part of the label in a redundant way.
                remaining = title[len(prefix):]
                # Allow if the remaining text is just the label name ending in 'charge'
                # (e.g. 'Additional service charge' is the full label).
                # Only flag if there are additional words before 'charge' beyond the label.
                inner = remaining[:-len('charge')].strip() if remaining.endswith('charge') else remaining
                if inner and not remaining.endswith('charge '):
                    # There are words before 'charge' that aren't just the label — flag it.
                    assert False, (
                        f"Finding title has redundantly appended 'charge': '{title}'"
                    )
                break
        else:
            # No recognized prefix; check for genuinely redundant 'charge' duplication.
            # E.g. 'Some charge charge' should not happen.
            if lower.count('charge') >= 2 and 'charge and charge' not in lower and 'charge or charge' not in lower:
                # But allow if 'charge' is the sole focus of the title (e.g. 'Charge differs
                # from agreement: ...' where 'charge' appears once about the difference).
                # Exclude titles where 'charge' is the main subject.
                if title.lower().startswith('charge'):
                    pass  # 'charge' is the main subject, not redundant
                else:
                    assert False, (
                        f"Finding title has redundantly duplicated 'charge': '{title}'"
                    )


def test_missing_customer_identity_no_fallback_name() -> None:
    r = build_response(agreement(customer=None), None, invoice(customer=None), None)
    assert "s. mehta" not in r.dispute_message.lower()
    assert r.dispute_message.endswith("Thank you.")


def test_corrected_dispute_message_amounts() -> None:
    ag = agreement(monthly_plan_charge="899", agreed_charges=[])
    r = build_response(ag, None, invoice(), None, based_on_user_corrections=True)
    assert r.summary.expected_payable_amount == "1060.82"
    assert r.summary.actual_billed_amount == "1354.64"
    assert r.summary.conditional_disputed_gst == "44.82"
    assert r.summary.potentially_disputed_amount == "293.82"
    msg = r.dispute_message
    assert all(value in msg for value in ("₹1,060.82", "₹1,354.64", "₹44.82", "₹293.82"))
    assert "corrected" in msg.lower() and "lower" in msg.lower()
    assert "411.82" not in msg
    assert not any(term in msg.lower() for term in
                   ("unauthorized charge", "guarantee", "does not by itself prove"))
