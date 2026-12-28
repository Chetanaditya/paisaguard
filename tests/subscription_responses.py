"""Build synthetic browser responses offline, using only the subscription domain models."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.subscriptions.cancellation.models import AssistanceRequest
from backend.app.subscriptions.cancellation.service import assist
from backend.app.subscriptions.models import Block, Document, Recalculate
from backend.app.subscriptions.preferences import Preferences
from backend.app.subscriptions.recommendations import recommend
from backend.app.subscriptions.schemas import Statement
from backend.app.subscriptions.service import Session
from backend.app.subscriptions.simulation import simulate

path = Path("audits/sarvam/fixtures/fixture_c_subscription.json")
months = [Statement(**s) for s in json.loads(path.read_text(encoding="utf8"))["statements"]]
docs = [Document(document_id=str(i), status="complete", start=s.start, end=s.end,
                 transactions=s.transactions, extracted_count=len(s.transactions),
                 verified_source_count=len(s.transactions),
                 evidence=[Block(text=t.excerpt) for t in s.transactions]) for i, s in enumerate(months)]
session = Session()
review = session.review(docs, None)
ids = ["software:canva pro", "entertainment:amazon prime"]
prefs = Preferences(rarely_used_ids=ids, monthly_savings_target="800")
edited = [s.model_dump(mode="json") for s in months]
edited[2]["transactions"][8]["amount"] = "499.00"
corrected = session.recalculate(Recalculate(analysis_id=review.analysis_id, statements=edited))
edited = [d.model_dump(mode="json", include={"start", "end", "transactions"}) for d in corrected.documents]
edited[2]["transactions"][8]["merchant"] = "Different subscription"
changed = session.recalculate(Recalculate(analysis_id=corrected.analysis_id, statements=edited))
partial = Session().review([docs[0].model_copy(update={"status": "partial"})], None)
responses = dict(analyze=review, recalculate=corrected, changed=changed, partial=partial,
                 recommendations=recommend(review.analysis, months, prefs),
                 simulate=simulate(review.analysis.candidates, [ids[0]]))
for current in (review, corrected, changed):
    for record in current.analysis.candidates:
        if record.eligible:
            for channel in ("unknown", "apple", "direct", "google_play", "third_party"):
                request = AssistanceRequest(analysis_id=current.analysis_id,
                                            subscription_id=record.subscription_id, billing_channel=channel)
                key = "|".join([current.analysis_id, record.subscription_id, channel])
                responses[key] = assist(current, request)
print(json.dumps({k: v.model_dump(mode="json", exclude_none="|" in k) for k, v in responses.items()}))
