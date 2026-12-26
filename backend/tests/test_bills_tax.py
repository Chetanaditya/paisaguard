"""Tests for BI-008/BI-009: GST arithmetic error handling.

These tests verify that GST arithmetic errors are correctly
decomposed into confirmed overcharges and conditional components.
"""

from __future__ import annotations

from decimal import Decimal

from backend.app.bills import build_response
from backend.tests.test_bills_engine import agreement, by_category, invoice
from backend.tests.test_bills_missing_price import plan_invoice


def test_a_pure_gst_arithmetic_error_not_conditional() -> None:
    """BI-008: Pure GST arithmetic error is not described as conditional.

    When the only error is a GST arithmetic mistake (not a charge
    discrepancy), the dispute message confirms the full amount
    as a confirmed arithmetic overcharge, without conditional wording.
    """
    inv = plan_invoice(tax_amount="200.00", total_payable="999.00")
    response = build_response(agreement(), None, inv, None)
    s = response.summary
    assert s.billed_tax == "200.00"
    assert s.correct_tax_on_billed_subtotal == "143.82"
    assert s.expected_tax == "143.82"
    assert s.conditional_disputed_gst == "0.00"
    assert s.confirmed_arithmetic_overcharge == "56.18"
    assert s.potentially_disputed_amount == "56.18"
    errors = by_category(response, "tax_error")
    assert len(errors) == 1 and errors[0].amount == "56.18" and errors[0].kind == "calculated"
    assert by_category(response, "tax_on_disputed_charges") == []
    # Dispute message: full amount confirmed, not described as conditional (H).
    msg = response.dispute_message
    assert "confirmed arithmetic overcharge" in msg
    assert "₹56.18" in msg and "₹143.82" in msg and "₹200.00" in msg
    assert "conditional" not in msg.lower()


def test_b_additional_charges_conditional_gst_only() -> None:
    r = build_response(agreement(), None, invoice(), None)
    assert r.summary.conditional_disputed_gst == "62.82"
    assert r.summary.confirmed_arithmetic_overcharge == "0.00"
    assert r.summary.potentially_disputed_amount == "411.82"
    assert not by_category(r, "tax_error")
    assert "₹62.82" in r.dispute_message and "₹411.82" in r.dispute_message


def test_c_combined_charges_and_gst_error_no_double_count() -> None:
    inv = invoice(tax_amount="250", total_payable="1398")
    response = build_response(agreement(), None, inv, None)
    s = response.summary
    assert s.actual_billed_amount == "1398.00"
    assert s.expected_payable_amount == "942.82"
    assert s.correct_tax_on_billed_subtotal == "206.64"
    assert s.expected_tax == "143.82"
    assert s.confirmed_arithmetic_overcharge == "43.36"
    assert s.conditional_disputed_gst == "62.82"
    assert s.potentially_disputed_amount == "455.18"
    # Identity: 349.00 charges + 62.82 conditional GST + 43.36 arithmetic = 455.18.
    assert Decimal("349.00") + Decimal("62.82") + Decimal("43.36") == Decimal(
        s.potentially_disputed_amount
    )
    assert by_category(response, "tax_error")[0].amount == "43.36"
    assert by_category(response, "tax_on_disputed_charges")[0].amount == "62.82"
    # Message distinguishes confirmed component from conditional remainder (H).
    msg = response.dispute_message
    assert "confirmed arithmetic overcharge" in msg
    assert all(value in msg for value in ("₹43.36", "₹411.82", "₹455.18", "₹62.82"))


def test_d_correct_invoice_no_tax_findings() -> None:
    r = build_response(agreement(), None, plan_invoice(), None)
    assert not by_category(r, "tax_error")
    assert not by_category(r, "tax_on_disputed_charges")
    assert r.summary.potentially_disputed_amount == "0.00"
    assert r.dispute_message == ""


def test_e_missing_tax_rate_withholds_decomposition() -> None:
    r = build_response(agreement(tax_rate_pct=None), None, invoice(tax_rate_pct=None), None)
    assert r.summary.correct_tax_on_billed_subtotal is None
    assert r.summary.conditional_disputed_gst is None
    assert r.summary.potentially_disputed_amount is None
    assert not by_category(r, "tax_error")


def test_f_tax_undercharge_not_an_overcharge() -> None:
    inv = plan_invoice(tax_amount="100", total_payable="899")
    r = build_response(agreement(), None, inv, None)
    assert by_category(r, "tax_error")[0].amount == "43.82"
    assert r.summary.confirmed_arithmetic_overcharge == "0.00"
    assert r.summary.potentially_disputed_amount == "0.00"
    assert "lower" in r.dispute_message and "overcharge" not in r.dispute_message


def test_g_rate_mismatch_withholds_conditional_decomposition() -> None:
    r = build_response(agreement(tax_rate_pct="12"), None, invoice(), None)
    assert by_category(r, "tax_rate_mismatch")
    assert r.summary.conditional_disputed_gst is None
    assert not by_category(r, "tax_on_disputed_charges")
    assert "GST rate" in r.dispute_message
