"""Generate synthetic financial document fixtures for the Sarvam API audit.

All documents are synthetic (fabricated for testing only). No real customer,
merchant, or financial data is used. Outputs: PDF + PNG per fixture plus a
machine-readable ground-truth JSON used by automated validation tests.
"""

import json
from datetime import date
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from PIL import Image, ImageDraw, ImageFont

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
FIXTURES.mkdir(parents=True, exist_ok=True)

GROUND_TRUTH = {}


def _text(c, x, y, s, size=10, bold=False):
    c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    c.drawString(x, y, s)


def _money(v):
    return f"\u20B9{v:,.2f}"


def make_pdf(path, lines):
    c = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    y = height - 40
    for line in lines:
        text, size, bold = line
        _text(c, 40, y, text, size=size, bold=bold)
        y -= 16
        if y < 40:
            c.showPage()
            y = height - 40
    c.save()


def make_png(path, lines, width=900, height=1100):
    img = Image.new("RGB", (width, height), "white")
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 22)
        font_bold = ImageFont.truetype("arialbd.ttf", 24)
    except Exception:
        font = ImageFont.load_default()
        font_bold = font
    y = 40
    for text, size, bold in lines:
        f = font_bold if bold else font
        d.text((40, y), text, fill="black", font=f)
        y += 34
        if y > height - 60:
            break
    img.save(path)


# ---------------------------------------------------------------------------
# Fixtures A & B: Two single-offer smartphone purchase quotations for
# Offer Intelligence manual testing. Same product and cash price; distinct
# fictional merchants; explicit charge classifications; totals cross-checked:
#   A: 2500*12 + 999 + 1499 = 32498
#   B: 2400*12 + 499 + 2000 = 31299
# ---------------------------------------------------------------------------
offer_a_lines = [
    ("SYNTHETIC TEST DOCUMENT - NOT A REAL QUOTATION", 10, True),
    ("TECHMART RETAIL PVT LTD", 16, True),
    ("Purchase Quotation", 13, True),
    ("Quote ID: Q-2025-1042", 11, False),
    ("Date: 2025-06-15", 11, False),
    ("Customer: R. Kumar", 11, False),
    ("", 8, False),
    ("Product: Galaxy S24 Ultra 512GB", 11, False),
    ("Cash price: \u20B930,000.00 (inclusive of GST)", 11, False),
    ("", 8, False),
    ("OFFER A - FINANCING TERMS", 12, True),
    ("  Down payment: \u20B90.00", 11, False),
    ("  Monthly EMI: \u20B92,500.00", 11, False),
    ("  Number of installments: 12", 11, False),
    ("  Total of installments: \u20B930,000.00", 11, False),
    ("  Processing fee: \u20B9999.00", 11, False),
    ("    Mandatory, payable separately (not included in EMI)", 11, False),
    ("  Protection plan: \u20B91,499.00", 11, False),
    ("    Optional, payable separately (not included in EMI)", 11, False),
    ("  Total payable: \u20B932,498.00", 11, True),
    ("", 8, False),
    ("Synthetic quotation generated for software testing only.", 9, False),
    ("No purchase, payment or credit is offered by this document.", 9, False),
    ("Authorised signatory: ____________", 10, False),
]

offer_b_lines = [
    ("SYNTHETIC TEST DOCUMENT - NOT A REAL QUOTATION", 10, True),
    ("GADGETHUB RETAIL LLP", 16, True),
    ("Purchase Quotation", 13, True),
    ("Quote ID: Q-2025-1043", 11, False),
    ("Date: 2025-06-15", 11, False),
    ("Customer: R. Kumar", 11, False),
    ("", 8, False),
    ("Product: Galaxy S24 Ultra 512GB", 11, False),
    ("Cash price: \u20B930,000.00 (inclusive of GST)", 11, False),
    ("", 8, False),
    ("OFFER B - FINANCING TERMS", 12, True),
    ("  Down payment: \u20B90.00", 11, False),
    ("  Monthly EMI: \u20B92,400.00", 11, False),
    ("  Number of installments: 12", 11, False),
    ("  Total of installments: \u20B928,800.00", 11, False),
    ("  Processing fee: \u20B9499.00", 11, False),
    ("    Mandatory, payable separately (not included in EMI)", 11, False),
    ("  Service package: \u20B92,000.00", 11, False),
    ("    Mandatory, payable separately (not included in EMI)", 11, False),
    ("  Total payable: \u20B931,299.00", 11, True),
    ("", 8, False),
    ("Synthetic quotation generated for software testing only.", 9, False),
    ("No purchase, payment or credit is offered by this document.", 9, False),
    ("Authorised signatory: ____________", 10, False),
]

make_pdf(FIXTURES / "fixture_a_smartphone_quotation.pdf", offer_a_lines)
make_png(FIXTURES / "fixture_a_smartphone_quotation.png", offer_a_lines)
make_pdf(FIXTURES / "fixture_b_smartphone_quotation.pdf", offer_b_lines)
make_png(FIXTURES / "fixture_b_smartphone_quotation.png", offer_b_lines)

GROUND_TRUTH["fixture_a_smartphone_quotation"] = {
    "synthetic": True,
    "merchant": "TechMart Retail Pvt Ltd",
    "document_type": "Purchase Quotation",
    "quote_id": "Q-2025-1042",
    "date": "2025-06-15",
    "customer": "R. Kumar",
    "product": "Galaxy S24 Ultra 512GB",
    "cash_price": "30000.00",
    "currency": "INR",
    "gst_included_in_cash_price": True,
    "offer": {
        "label": "Offer A",
        "monthly_emi": "2500.00",
        "duration_months": "12",
        "down_payment": "0.00",
        "processing_fee": "999.00",
        "protection_plan": "1499.00",
        "charges": [
            {"kind": "processing", "label": "Processing fee", "amount": "999.00",
             "mandatory": "mandatory", "included_in_emi": False},
            {"kind": "addon", "label": "Protection plan", "amount": "1499.00",
             "mandatory": "optional", "included_in_emi": False},
        ],
        "total_payable": "32498.00",
    },
}

GROUND_TRUTH["fixture_b_smartphone_quotation"] = {
    "synthetic": True,
    "merchant": "GadgetHub Retail LLP",
    "document_type": "Purchase Quotation",
    "quote_id": "Q-2025-1043",
    "date": "2025-06-15",
    "customer": "R. Kumar",
    "product": "Galaxy S24 Ultra 512GB",
    "cash_price": "30000.00",
    "currency": "INR",
    "gst_included_in_cash_price": True,
    "offer": {
        "label": "Offer B",
        "monthly_emi": "2400.00",
        "duration_months": "12",
        "down_payment": "0.00",
        "processing_fee": "499.00",
        "service_package": "2000.00",
        "charges": [
            {"kind": "processing", "label": "Processing fee", "amount": "499.00",
             "mandatory": "mandatory", "included_in_emi": False},
            {"kind": "addon", "label": "Service package", "amount": "2000.00",
             "mandatory": "mandatory", "included_in_emi": False},
        ],
        "total_payable": "31299.00",
    },
}

# ---------------------------------------------------------------------------
# Fixture B: Broadband invoice + subscription agreement
# ---------------------------------------------------------------------------
invoice_lines = [
    ("NETFIBER BROADBAND", 16, True),
    ("Tax Invoice", 13, True),
    ("Invoice ID: INV-8821", 11, False),
    ("Date: 2025-07-01", 11, False),
    ("Customer: S. Mehta", 11, False),
    ("", 8, False),
    ("Plan: Fiber 100 Mbps", 11, False),
    ("Subscription period: 2025-07-01 to 2025-07-31", 11, False),
    ("", 8, False),
    ("Plan charge: \u20B9999.00", 11, False),
    ("CGST 9%: \u20B989.91", 11, False),
    ("SGST 9%: \u20B989.91", 11, False),
    ("Total: \u20B91,178.82", 11, False),
    ("", 8, False),
    ("Payment mode: Auto-debit", 10, False),
    ("Authorised signatory: ____________", 10, False),
]

agreement_lines = [
    ("NETFIBER BROADBAND", 16, True),
    ("Subscription Agreement", 13, True),
    ("Agreement ID: SA-5510", 11, False),
    ("Date: 2025-06-25", 11, False),
    ("Customer: S. Mehta", 11, False),
    ("", 8, False),
    ("Plan: Fiber 100 Mbps", 11, False),
    ("Monthly charge: \u20B9999.00", 11, False),
    ("Auto-renew: Yes", 11, False),
    ("Cancellation fee: \u20B9499.00", 11, False),
    ("Billing cycle: Monthly", 11, False),
    ("", 8, False),
    ("Authorised signatory: ____________", 10, False),
]

make_pdf(FIXTURES / "fixture_b_broadband_invoice.pdf", invoice_lines)
make_png(FIXTURES / "fixture_b_broadband_invoice.png", invoice_lines)
make_pdf(FIXTURES / "fixture_b_subscription_agreement.pdf", agreement_lines)
make_png(FIXTURES / "fixture_b_subscription_agreement.png", agreement_lines)

GROUND_TRUTH["fixture_b_broadband_invoice"] = {
    "merchant": "NetFiber Broadband",
    "document_type": "Tax Invoice",
    "invoice_id": "INV-8821",
    "date": "2025-07-01",
    "customer": "S. Mehta",
    "plan": "Fiber 100 Mbps",
    "subscription_period": "2025-07-01 to 2025-07-31",
    "plan_charge": "999.00",
    "cgst": "89.91",
    "sgst": "89.91",
    "total": "1178.82",
    "currency": "INR",
}
GROUND_TRUTH["fixture_b_subscription_agreement"] = {
    "merchant": "NetFiber Broadband",
    "document_type": "Subscription Agreement",
    "agreement_id": "SA-5510",
    "date": "2025-06-25",
    "customer": "S. Mehta",
    "plan": "Fiber 100 Mbps",
    "monthly_charge": "999.00",
    "auto_renew": "Yes",
    "cancellation_fee": "499.00",
    "billing_cycle": "Monthly",
    "currency": "INR",
}

# ---------------------------------------------------------------------------
# Fixture B-discrepancy: agreement vs invoice with unauthorized-looking
# (absent-from-agreement) charges. GST math on the invoice is correct;
# the disputed amount is conditional pending provider clarification.
#   Expected: 799 * 1.18 = 942.82
#   Disputed before GST: 199 + 150 = 349.00 ; GST on it: 62.82 ; total 411.82
# ---------------------------------------------------------------------------
discrepancy_agreement_lines = [
    ("SYNTHETIC TEST DOCUMENT - NOT A REAL AGREEMENT", 10, True),
    ("NETFIBER BROADBAND", 16, True),
    ("Service Agreement", 13, True),
    ("Agreement ID: SA-2025-0771", 11, False),
    ("Date: 2025-06-25", 11, False),
    ("Customer: S. Mehta", 11, False),
    ("Account: NB-8842", 11, False),
    ("", 8, False),
    ("Service: Fiber 100 Mbps", 11, False),
    ("Billing period: 2025-07-01 to 2025-07-31", 11, False),
    ("", 8, False),
    ("Monthly broadband plan: \u20B9799.00 (excluding GST)", 11, False),
    ("GST: 18%", 11, False),
    ("Entertainment add-on: Not included in this agreement", 11, False),
    ("Additional paid services require prior customer approval.", 11, False),
    ("Expected monthly payable: \u20B9942.82", 11, True),
    ("", 8, False),
    ("Synthetic fixture generated for software testing only.", 9, False),
    ("Authorised signatory: ____________", 10, False),
]

discrepancy_invoice_lines = [
    ("SYNTHETIC TEST DOCUMENT - NOT A REAL INVOICE", 10, True),
    ("NETFIBER BROADBAND", 16, True),
    ("Tax Invoice", 13, True),
    ("Invoice ID: INV-2025-0917", 11, False),
    ("Date: 2025-07-01", 11, False),
    ("Customer: S. Mehta", 11, False),
    ("Account: NB-8842", 11, False),
    ("", 8, False),
    ("Billing period: 2025-07-01 to 2025-07-31", 11, False),
    ("", 8, False),
    ("Broadband plan: \u20B9799.00", 11, False),
    ("Entertainment add-on: \u20B9199.00", 11, False),
    ("Additional service charge: \u20B9150.00", 11, False),
    ("Subtotal: \u20B91,148.00", 11, False),
    ("GST at 18%: \u20B9206.64", 11, False),
    ("Total payable: \u20B91,354.64", 11, True),
    ("", 8, False),
    ("Synthetic fixture generated for software testing only.", 9, False),
    ("Authorised signatory: ____________", 10, False),
]

make_pdf(FIXTURES / "fixture_b_discrepancy_agreement.pdf", discrepancy_agreement_lines)
make_png(FIXTURES / "fixture_b_discrepancy_agreement.png", discrepancy_agreement_lines)
make_pdf(FIXTURES / "fixture_b_discrepancy_invoice.pdf", discrepancy_invoice_lines)
make_png(FIXTURES / "fixture_b_discrepancy_invoice.png", discrepancy_invoice_lines)

GROUND_TRUTH["fixture_b_discrepancy_agreement"] = {
    "synthetic": True,
    "merchant": "NetFiber Broadband",
    "document_type": "Service Agreement",
    "agreement_id": "SA-2025-0771",
    "date": "2025-06-25",
    "customer": "S. Mehta",
    "account_reference": "NB-8842",
    "service": "Fiber 100 Mbps",
    "billing_period": "2025-07-01 to 2025-07-31",
    "monthly_plan_charge": "799.00",
    "gst_rate_pct": "18",
    "entertainment_addon_included": False,
    "additional_services_require_approval": True,
    "expected_monthly_payable": "942.82",
    "currency": "INR",
}
GROUND_TRUTH["fixture_b_discrepancy_invoice"] = {
    "synthetic": True,
    "merchant": "NetFiber Broadband",
    "document_type": "Tax Invoice",
    "invoice_id": "INV-2025-0917",
    "date": "2025-07-01",
    "customer": "S. Mehta",
    "account_reference": "NB-8842",
    "billing_period": "2025-07-01 to 2025-07-31",
    "line_items": [
        {"label": "Broadband plan", "amount": "799.00"},
        {"label": "Entertainment add-on", "amount": "199.00"},
        {"label": "Additional service charge", "amount": "150.00"},
    ],
    "subtotal": "1148.00",
    "gst_rate_pct": "18",
    "gst_amount": "206.64",
    "total_payable": "1354.64",
    "currency": "INR",
    "expected": {
        "expected_payable": "942.82",
        "potentially_disputed_before_gst": "349.00",
        "associated_gst": "62.82",
        "total_potentially_disputed": "411.82",
        "confirmed_arithmetic_overcharge": "0.00",
        "invoice_gst_mathematically_correct": True,
        "classification_note": (
            "Charges absent from the agreement are conditional pending provider "
            "clarification, not proven unauthorized."
        ),
    },
}

# ---------------------------------------------------------------------------
# Fixture C: Three months of synthetic transaction statements
# ---------------------------------------------------------------------------
months = [
    ("2025-06", [
        ("2025-06-05", "TECHMART RETAIL", "EMI - Galaxy S24 Ultra", "2500.00", "DEBIT"),
        ("2025-06-10", "NETFIBER BROADBAND", "Monthly broadband plan", "1178.82", "DEBIT"),
        ("2025-06-15", "SALARY CREDIT", "Monthly salary", "45000.00", "CREDIT"),
        ("2025-06-20", "GROCERY MART", "Supermarket purchase", "1250.00", "DEBIT"),
    ]),
    ("2025-07", [
        ("2025-07-05", "TECHMART RETAIL", "EMI - Galaxy S24 Ultra", "2500.00", "DEBIT"),
        ("2025-07-01", "NETFIBER BROADBAND", "Monthly broadband plan", "1178.82", "DEBIT"),
        ("2025-07-10", "SALARY CREDIT", "Monthly salary", "45000.00", "CREDIT"),
        ("2025-07-18", "OTT STREAMING", "Monthly subscription", "199.00", "DEBIT"),
    ]),
    ("2025-08", [
        ("2025-08-05", "TECHMART RETAIL", "EMI - Galaxy S24 Ultra", "2500.00", "DEBIT"),
        ("2025-08-01", "NETFIBER BROADBAND", "Monthly broadband plan", "1178.82", "DEBIT"),
        ("2025-08-10", "SALARY CREDIT", "Monthly salary", "45000.00", "CREDIT"),
        ("2025-08-22", "FOOD DELIVERY", "Restaurant order", "340.00", "DEBIT"),
    ]),
]

for month, txns in months:
    lines = [
        ("SYNTHETIC BANK - TRANSACTION STATEMENT", 15, True),
        (f"Statement period: {month}-01 to {month}-28", 11, False),
        ("Account: ****1234 (Synthetic)", 11, False),
        ("", 8, False),
        ("Date        Merchant                Description                    Amount     Type", 9, False),
        ("-" * 70, 9, False),
    ]
    for d, mch, desc, amt, typ in txns:
        lines.append((f"{d}  {mch:<20} {desc:<28} \u20B9{amt:>8}  {typ}", 9, False))
    lines += [
        ("", 8, False),
        (f"Total debits this month: \u20B9{sum(float(a) for _,_,_,a,t in txns if t=='DEBIT'):,.2f}", 10, True),
        ("This is a synthetic statement for audit testing only.", 8, False),
    ]
    key = f"fixture_c_statement_{month}"
    make_pdf(FIXTURES / f"{key}.pdf", lines)
    make_png(FIXTURES / f"{key}.png", lines)
    GROUND_TRUTH[key] = {
        "statement_period": f"{month}-01 to {month}-28",
        "transactions": [
            {"date": d, "merchant": mch, "description": desc, "amount": amt, "type": typ}
            for d, mch, desc, amt, typ in txns
        ],
    }

# Write ground truth
(FIXTURES / "ground_truth.json").write_text(
    json.dumps(GROUND_TRUTH, indent=2, ensure_ascii=False), encoding="utf-8"
)

print("Fixtures generated in", FIXTURES)
print("Ground truth keys:", ", ".join(GROUND_TRUTH))
