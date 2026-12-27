import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.subscriptions.engine import analyze
from backend.app.subscriptions.models import Document
from backend.app.subscriptions.preferences import Preferences
from backend.app.subscriptions.recommendations import recommend
from backend.app.subscriptions.routes import COOKIE
from backend.app.subscriptions.schemas import Statement, Transaction
from backend.app.subscriptions.service import Session, TTL

ROOT = Path(__file__).resolve().parents[2]
DATA = json.loads((ROOT / "audits/sarvam/fixtures/fixture_c_subscription.json").read_text(encoding="utf8"))
MONTHS = tuple(Statement(**s) for s in DATA["statements"])
BASE = analyze(MONTHS)
CANVA = "software:canva pro"
PRIME = "entertainment:amazon prime"
NETFLIX = "entertainment:netflix"
GYM = "fitness:gym membership"
SPOTIFY = "music:spotify"
ALL = [CANVA, PRIME, NETFLIX, GYM, SPOTIFY]
ENDPOINT = "/api/subscriptions/recommendations"


def ledger(name="Netflix", prices=(100, 100, 100)):
    return [Transaction(merchant=name, narration=name, date=date(2025, i, 12), amount=a,
                        direction="debit", document_id="sample", excerpt=name)
            for i, a in enumerate(prices, 1)]


def period(*rows, end="2025-03-31"):
    return Statement(start="2025-01-01", end=end, transactions=rows)


def result(**kwargs):
    return recommend(BASE, MONTHS, Preferences(**kwargs))


def test_automatic_facts_and_estimates():
    auto = recommend(BASE, MONTHS)
    assert auto == result() and auto.plan is None
    price, cost, overlap = auto.recommendations
    assert price.title == "Your Canva Pro payment increased by 20.04%"
    assert [v.amount for v in price.evidence] == [499, 599]
    assert "₹1,200.00" in price.explanation and price.potential_monthly_savings is None
    assert cost.subscription_ids == (GYM,) and cost.spending_share_percent == Decimal("45.10")
    assert cost.potential_annual_savings is None and not cost.eligible_for_plan
    assert overlap.combined_monthly == 498 and overlap.combined_annual == 5976
    assert "other benefits" in overlap.explanation
    assert {(a.keep_ids, a.discontinue_id, a.potential_monthly_savings)
            for a in overlap.alternatives} == {((PRIME,), NETFLIX, 199), ((NETFLIX,), PRIME, 299)}
    assert overlap.potential_monthly_savings is None
    assert not auto.one_time_opportunities


def test_decrease_is_not_an_opportunity():
    auto = recommend(analyze([period(*ledger(prices=(599, 599, 499)))]))
    assert all(r.category != "price_increase" for r in auto.recommendations)
    assert auto.plan is None


@pytest.mark.parametrize("first,second,expected", [
    ("Google One", "iCloud", True), ("Spotify", "Apple Music Subscription", True),
    ("Canva Pro", "Adobe Express Subscription", True),
    ("Canva Pro", "Cloud Subscription", False), ("Spotify", "Amazon Prime", False),
    ("Netflix", "Unknown", False),
])
def test_specific_service_functions(first, second, expected):
    auto = recommend(analyze([period(*ledger(first), *ledger(second))]))
    assert any(r.category == "overlap" for r in auto.recommendations) is expected


def test_threshold_and_renewal_window():
    auto = recommend(BASE, MONTHS, threshold=Decimal(50), window=7)
    assert not any(r.category == "high_cost" for r in auto.recommendations)
    alert, = auto.alerts
    assert alert.subscription_ids == (NETFLIX,) and alert.estimated_renewal == date(2025, 9, 5)
    assert alert.projected_payment == 199 and alert.confidence == "estimated"
    assert len(result().alerts) == 5


def test_zero_and_unknown():
    summary = analyze([period(*ledger("Rent"), *ledger("Unknown"))])
    auto = recommend(summary, preferences=Preferences(monthly_savings_target="1"))
    assert not auto.recommendations and auto.plan.reduction_percent is None
    assert auto.plan.monthly_shortfall == 1
    for r in summary.candidates:
        with pytest.raises(ValueError):
            recommend(summary, preferences=Preferences(rarely_used_ids=[r.subscription_id]))


def test_duplicate_is_separate():
    rows = ledger()
    extra = rows[-1].model_copy(update={"transaction_id": "extra"})
    auto = recommend(analyze([period(*rows, extra)]), preferences=Preferences(rarely_used_ids=[NETFLIX]))
    item, = auto.one_time_opportunities
    assert item.potential_one_time_recovery == 100
    assert item.potential_monthly_savings is item.potential_annual_savings is None
    assert item.requires_confirmation and len(item.evidence) == 2
    assert auto.plan.potential_annual_savings == 1200


@pytest.mark.parametrize("start,end,observed", [
    ("2025-04-01", "2025-04-30", True),
    ("2025-04-04", "2025-04-30", False),
    ("2025-04-01", "2025-04-13", False),
    ("2025-05-01", "2025-05-31", False),
])
def test_absence_requires_continuous_coverage(start, end, observed):
    statements = [period(*ledger()), Statement(start=start, end=end, transactions=[])]
    report = recommend(analyze(statements), statements)
    missing = [a for a in report.alerts if a.category == "payment_missing"]
    assert bool(missing) == observed
    if observed:
        assert missing[0].title == "Payment no longer observed."
        assert missing[0].potential_monthly_savings is None
    assert report.plan is None


def test_primary_plan_uses_preference_once():
    before = BASE.model_dump()
    report = result(essential_ids=[SPOTIFY, GYM], rarely_used_ids=[PRIME, CANVA],
                    monthly_savings_target="800")
    plan = report.plan
    assert plan.selected_ids == (CANVA, PRIME)
    assert plan.potential_monthly_savings == 898 and plan.potential_annual_savings == 10776
    assert plan.revised_monthly == 1317 and plan.revised_annual == 15804
    assert plan.target_achieved and plan.monthly_excess == 98
    assert plan.target_progress_percent == Decimal("112.25")
    assert plan.reduction_percent == Decimal("40.54")
    assert set(plan.selection_reasons) == {CANVA, PRIME}
    assert report == result(essential_ids=[GYM, SPOTIFY], rarely_used_ids=[CANVA, PRIME],
                            monthly_savings_target="800")
    assert BASE.model_dump() == before


@pytest.mark.parametrize("target,chosen,savings,shortfall", [
    ("0", set(), 0, 0), ("318", {NETFLIX, SPOTIFY}, 318, 0),
    ("200", {PRIME}, 299, 0), ("1000", {NETFLIX, SPOTIFY, PRIME}, 617, 383),
])
def test_minimum_count_then_excess(target, chosen, savings, shortfall):
    plan = result(rarely_used_ids=[NETFLIX, SPOTIFY, PRIME], monthly_savings_target=target).plan
    assert set(plan.selected_ids) == chosen and plan.potential_monthly_savings == savings
    assert plan.monthly_shortfall == shortfall


def test_all_protected_and_shortfall():
    report = result(protected_ids=ALL, monthly_savings_target=1000)
    assert not report.plan.selected_ids and report.plan.monthly_shortfall == 1000
    assert all(not r.alternatives for r in report.recommendations)
    plan = result(rarely_used_ids=[CANVA], monthly_savings_target=1000).plan
    assert plan.selected_ids == (CANVA,) and plan.monthly_shortfall == 401
    assert plan.potential_monthly_savings == 599 and not plan.target_achieved


def test_no_target_multiple_insights_and_dismissal():
    prefs = Preferences(rarely_used_ids=[CANVA])
    report = recommend(BASE, MONTHS, prefs, threshold=Decimal(20))
    assert sum(CANVA in item.subscription_ids for item in report.recommendations) == 3
    assert report.plan.monthly_savings_target is report.plan.target_achieved is None
    assert report.plan.potential_monthly_savings == 599
    key = result().recommendations[0].recommendation_id
    hidden = result(dismissed_recommendation_ids=[key])
    assert hidden.recommendations == result().recommendations[1:]
    assert hidden.existing_monthly == 2215


@pytest.fixture
def api():
    gateway = Mock()
    app = create_app(Settings(), gateway)
    service = app.state.subscription_service
    token, session = service.session(None, create=True)
    docs = [Document(document_id=str(i), status="complete", masked_account="****0042",
                     start=s.start, end=s.end, transactions=s.transactions) for i, s in enumerate(MONTHS)]
    review = session.review(docs, None)
    with TestClient(app) as client:
        client.cookies.set(COOKIE, token)
        yield client, session, review
    assert gateway.mock_calls == []


@pytest.mark.parametrize("prefs", [
    {"essential_ids": [PRIME], "rarely_used_ids": [PRIME]},
    {"protected_ids": [GYM], "rarely_used_ids": [GYM]},
    {"rarely_used_ids": ["unknown"]}, {"essential_ids": [PRIME, PRIME]},
    {"monthly_savings_target": "-1"}, {"monthly_savings_target": "abc"},
    {"monthly_savings_target": 1.23}, {"monthly_savings_target": "NaN"},
    {"dismissed_recommendation_ids": ["missing"]}, {"existing_monthly": 1},
])
def test_invalid_preferences(api, prefs):
    client, _, review = api
    response = client.post(ENDPOINT, json={"analysis_id": review.analysis_id, "preferences": prefs})
    assert response.status_code == 422 and "error" in response.json()


def test_authorized_api_and_recalculation(api):
    client, _, review = api
    body = {"analysis_id": review.analysis_id}
    automatic = client.post(ENDPOINT, json=body).json()
    assert automatic == review.recommendations.model_dump(mode="json")
    res = client.post(ENDPOINT, json={**body, "monthly_savings_target": "800",
                                      "preferences": {"rarely_used_ids": [PRIME, CANVA]},
                                      "dismissed_recommendation_ids": [
                                          automatic["recommendations"][0]["recommendation_id"]]})
    assert res.json()["plan"]["potential_monthly_savings"] == "898.00"
    assert all(i["category"] != "price_increase" for i in res.json()["recommendations"])
    statements = [s.model_dump(mode="json") for s in MONTHS]
    statements[2]["transactions"][8]["amount"] = "499.00"
    revised = client.post("/api/subscriptions/recalculate", json={**body, "statements": statements}).json()
    assert revised["recommendations"]["existing_monthly"] == "2115.00"
    assert all(i["category"] != "price_increase" for i in revised["recommendations"]["recommendations"])
    assert client.post(ENDPOINT, json={"analysis_id": revised["analysis_id"]}).json() == revised["recommendations"]


def test_session_isolation_and_expiry(api):
    client, session, review = api
    token, other = client.app.state.subscription_service.session(None, create=True)
    assert isinstance(other, Session)
    body = {"analysis_id": review.analysis_id}
    with TestClient(client.app) as stranger:
        stranger.cookies.set(COOKIE, token)
        assert stranger.post(ENDPOINT, json=body).status_code == 404
    session.touched -= TTL + 1
    assert client.post(ENDPOINT, json=body).status_code == 404


def test_incomplete_review(api):
    client, session, review = api
    partial = session.review([review.documents[0].model_copy(update={"status": "partial"})], None)
    assert partial.recommendations is None and partial.analysis_id is None
    session.reviews["incomplete"] = partial
    assert client.post(ENDPOINT, json={"analysis_id": "incomplete"}).status_code == 422


def test_bounded_large_set():
    rows = [t for i in range(200) for t in ledger(f"Tool{i} subscription", (100 + i,) * 3)]
    summary = analyze([period(*rows)])
    prefs = Preferences(rarely_used_ids=[c.subscription_id for c in summary.candidates],
                        monthly_savings_target=12000)
    report = recommend(summary, preferences=prefs)
    assert report.plan.target_achieved and report.plan.search_limited
    assert len(report.plan.selected_ids) == len(set(report.plan.selected_ids))
