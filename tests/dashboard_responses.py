"""Build real response models using existing synthetic inputs and offline calculations."""
import contextlib
import io
import json
import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.tests.test_offers_engine import offer_a, offer_b, build_response as compare
from backend.tests.test_bills_engine import agreement, invoice, build_response as bill
from backend.tests.test_bills_missing_price import unpriced_plan, plan_invoice
from backend.app.subscriptions.simulation import simulate
from backend.tests.test_subscriptions_recommendations import ledger, period, analyze, recommend

with contextlib.redirect_stdout(io.StringIO()):
    data = runpy.run_path("tests/subscription_responses.py")

updated = agreement(monthly_plan_charge="899")
updated = updated.model_copy(update={"agreed_charges": [
    updated.agreed_charges[0].model_copy(update={"amount": "899"})]})
rows = ledger()
extra = rows[-1].model_copy(update={"transaction_id": "extra"})
duplicate = analyze([period(*rows, extra)])
models = {
    "duplicate": duplicate,
    "duplicateReport": recommend(duplicate),
    "offer": compare(offer_a(), None, offer_b(), None, None),
    "editedOffer": compare(offer_a(monthly_emi="2600"), None, offer_b(), None, None,
                           based_on_user_corrections=True),
    "bill": bill(agreement(), None, invoice(), None),
    "editedBill": bill(updated, None, invoice(), None, based_on_user_corrections=True),
    "gst": bill(agreement(), None, plan_invoice(tax_amount="200", total_payable="999"), None),
    "combined": bill(agreement(), None, invoice(tax_amount="250", total_payable="1398"), None),
    "missing": bill(unpriced_plan(), None, plan_invoice("other"), None),
    "mismatch": bill(agreement(), None, invoice(provider="Other Telecom"), None),
    "manual": simulate(data["review"].analysis.candidates, data["ids"] + ["entertainment:netflix"]),
    **{key: data["responses"][key] for key in ("analyze", "recalculate", "partial", "recommendations")},
}
print(json.dumps({key: value.model_dump(mode="json") for key, value in models.items()}))
