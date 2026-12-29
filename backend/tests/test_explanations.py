import base64
import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.errors import ApiError, SarvamError
from backend.app.explanation_source import Source, subscription_source
from backend.app import explanations
from backend.app.main import create_app
from backend.app.sarvam_client import SarvamGateway
from backend.app.subscriptions.models import Document
from backend.app.subscriptions.routes import COOKIE
from backend.app.subscriptions.schemas import Statement, Transaction

MP3 = b"ID3\x04mock-clip"


class FakeSarvam:
    def __init__(self):
        self.text = self.text_to_speech = self
        self.translations = []
        self.speech = []
        self.broken = False

    def translate(self, **kwargs):
        self.translations.append(kwargs)
        assert kwargs["model"] == "mayura:v1"
        assert kwargs["source_language_code"] == "en-IN"
        assert kwargs["request_options"]["max_retries"] == 0
        assert 0 < len(kwargs["input"]) <= 1000 and "PRIVATE" not in kwargs["input"]
        assert not any(c in kwargs["input"] for c in ("₹", "%", "Netflix"))
        script = "भाषा" if kwargs["target_language_code"] == "hi-IN" else "వివరణ"
        slots = re.findall(r"\[PG\d+\]", kwargs["input"])
        if self.broken:
            slots.append("[PG99]")
        return SimpleNamespace(translated_text=f"{script} " + " ".join(slots))

    def convert(self, **kwargs):
        self.speech.append(kwargs)
        assert kwargs["model"] == "bulbul:v3" and kwargs["output_audio_codec"] == "mp3"
        assert kwargs["request_options"]["max_retries"] == 0
        assert "PRIVATE" not in kwargs["text"] and "[PG" not in kwargs["text"]
        clip = base64.b64encode(MP3).decode() if not self.broken else "unexpected"
        return SimpleNamespace(audios=[clip])


@pytest.fixture
def mock_app():
    settings = Settings()
    sdk = FakeSarvam()
    return create_app(settings, SarvamGateway(settings, client=sdk)), sdk


def action(client, kind, revision, operation="explain", **fields):
    return client.post(f"/api/{kind}/explanation", json={"revision": revision, "operation": operation, **fields})


def offers_payload():
    return {
        "offer_a": {"description": "Same laptop", "monthly_emi": "1000.01", "installments": 12},
        "offer_b": {"description": "Same laptop", "monthly_emi": "1000", "installments": 12},
        "source_evidence_a": {"text": "PRIVATE"},
    }


def test_pair_explanations_authority_cache_and_clear(mock_app):
    app, sdk = mock_app
    with TestClient(app) as client:
        payload = offers_payload()
        result = client.post("/api/offers/recalculate", json=payload).json()
        revision = result["explanation_id"]
        assert action(client, "bills", revision).status_code == 404
        assert action(client, "offers", revision, amount="999.99").status_code == 422
        assert action(client, "offers", "x" * 43).status_code == 404
        english = action(client, "offers", revision).json()
        assert "₹0.12 less" in english["text"] and "corrected" in english["text"]
        assert not sdk.translations and not sdk.speech
        for language in ("hi-IN", "te-IN"):
            response = action(client, "offers", revision, language=language)
            assert response.headers["cache-control"] == "no-store"
            explained = response.json()
            assert "₹12000.12" in explained["text"]
            assert explained == action(client, "offers", revision, language=language).json()
            assert action(client, "offers", revision, "listen", language=language, text_id="a" * 64).status_code == 409
            for _ in range(2):
                audio = action(client, "offers", revision, "listen", language=language, text_id=explained["text_id"])
                assert audio.headers["content-type"] == "audio/mpeg"
                assert audio.content == MP3
            assert sdk.speech[-1]["text"] == explained["text"]
        assert len(sdk.translations) == 2 and len(sdk.speech) == 2
        payload["offer_b"]["monthly_emi"] = "1500"
        next_revision = client.post("/api/offers/recalculate", json={
            **payload, "explanation_id": revision,
        }).json()["explanation_id"]
        assert action(client, "offers", revision, language="hi-IN").status_code == 404
        assert "Offer A would cost ₹5999.88 less" in action(client, "offers", next_revision).json()["text"]
        assert action(client, "offers", next_revision, "clear").status_code == 204
        assert action(client, "offers", next_revision).status_code == 404
        assert not app.state.explanations.cache


def test_bill_explanation_and_explicit_failure_retries(mock_app):
    app, sdk = mock_app
    with TestClient(app) as client:
        result = client.post("/api/bills/recalculate", json={
            "agreement": {"provider": "Demo Broadband", "monthly_plan_charge": "100"},
            "invoice": {"provider": "Demo Broadband", "total_payable": "150", "subtotal": "100",
                        "tax_rate_pct": "18", "tax_amount": "18",
                        "line_items": [{"label": "Plan", "kind": "plan", "amount": "100"}]},
            "source_evidence_b": {"text": "PRIVATE"},
        }).json()
        revision = result["explanation_id"]
        english = action(client, "bills", revision).json()
        assert "₹150.00" in english["text"]
        assert f"{result['summary']['tax_rate_pct']}%" in english["text"]
        assert "arithmetic" in english["text"]
        sdk.broken = True
        assert action(client, "bills", revision, language="hi-IN").status_code == 502
        assert len(sdk.translations) == 1
        assert action(client, "bills", revision, "listen", text_id=english["text_id"]).status_code == 502
        assert len(sdk.speech) == 1
        assert action(client, "bills", revision).json() == english
        sdk.broken = False
        assert action(client, "bills", revision, language="hi-IN").status_code == 200
        assert action(client, "bills", revision, "listen", text_id=english["text_id"]).content == MP3
        assert len(sdk.translations) == len(sdk.speech) == 2


def test_subscription_cookie_correction_clear_and_expiry(mock_app, monkeypatch):
    app, sdk = mock_app
    backend = app.state.subscription_service
    token, session = backend.session(None, create=True)
    transactions = tuple(Transaction(
        date=date(2025, month, 5), merchant=merchant, narration="PRIVATE", excerpt="PRIVATE",
        amount=amount, direction="debit", document_id="test",
    ) for merchant, amounts in (("Netflix", ("100.00", "100.00", "125.00")),
                                ("Amazon Prime", ("250.00", "250.00", "200.00")))
        for month, amount in enumerate(amounts, start=1))
    doc = Document(document_id="test", status="complete", start=date(2025, 1, 1),
                   end=date(2025, 3, 31), transactions=transactions)
    review = session.review([doc], date(2025, 3, 31))
    with TestClient(app) as client, TestClient(app) as other:
        assert action(other, "subscriptions", review.analysis_id).json()["error"]["code"] == "unknown_session"
        other_token, _ = backend.session(None, create=True)
        other.cookies.set(COOKIE, other_token)
        assert action(other, "subscriptions", review.analysis_id).json()["error"]["code"] == "unknown_analysis"
        client.cookies.set(COOKIE, token)
        result = action(client, "subscriptions", review.analysis_id).json()["text"]
        assert all(value in result for value in ("self-reported", "unverified", "Netflix", "2025-03-05", "25.00%"))
        assert "₹200.00 if billing stops" in result and "-20.00%" not in result
        translated = action(client, "subscriptions", review.analysis_id, language="te-IN").json()["text"]
        assert all(value in translated for value in ("Netflix", "2025-03-05", "25.00%"))
        assert "Netflix" not in sdk.translations[0]["input"]
        correction = client.post("/api/subscriptions/recalculate", json={
            "analysis_id": review.analysis_id,
            "statements": [doc.model_dump(mode="json", include={"start", "end", "transactions"})],
        }).json()
        assert action(client, "subscriptions", review.analysis_id).status_code == 404
        assert action(client, "subscriptions", correction["analysis_id"], "clear").status_code == 204
        assert action(client, "subscriptions", correction["analysis_id"]).status_code == 404
        monkeypatch.setattr(session, "touched", float("-inf"))
        assert action(client, "subscriptions", correction["analysis_id"]).json()["error"]["code"] == "unknown_session"


@pytest.mark.parametrize("statement_count", [2, 3])
@pytest.mark.parametrize("bad_marker", ["", "[PG 4]", "[PG0]"])
def test_subscription_fixture_hindi_preserves_all_facts(mock_app, statement_count, bad_marker):
    app, sdk = mock_app
    fixture = Path(__file__).resolve().parents[2] / "audits/sarvam/fixtures/fixture_c_subscription.json"
    statements = [Statement.model_validate(data) for data in
                  json.loads(fixture.read_text(encoding="utf-8"))["statements"][:statement_count]]
    docs = [Document(document_id=str(i), status="complete", **statement.model_dump())
            for i, statement in enumerate(statements)]
    token, session = app.state.subscription_service.session(None, create=True)
    review = session.review(docs, None)
    source = subscription_source(review)
    expected = (("₹0.00", "₹0.00") if statement_count == 2 else
                ("₹6445.00", "₹2215.00", "Canva Pro (2025-08-16)", "20.04%", "₹299.00"))
    assert source.values == expected
    last = f"[PG{len(expected) - 1}]"
    translate = sdk.translate

    def bad_hindi(**kwargs):
        result = translate(**kwargs)
        if kwargs["target_language_code"] == "hi-IN":
            result.translated_text = result.translated_text.replace(last, bad_marker)
        return result

    sdk.translate = bad_hindi
    # Reproduce the original validation failure without contacting Sarvam.
    broken = sdk.translate(input=source.template, source_language_code="en-IN", target_language_code="hi-IN",
                           model="mayura:v1", request_options={"max_retries": 0})
    reason = "placeholder_identity" if bad_marker == "[PG0]" else "placeholder_missing_or_malformed"
    with pytest.raises(SarvamError) as old_failure:
        source.translated(broken.translated_text, "hi-IN")
    assert old_failure.value.details["reason"] == reason
    sdk.translations.clear()
    with pytest.raises(SarvamError) as local_failure:
        replace(source, hindi_template=source.hindi_template.replace(last, bad_marker)).local_text("hi-IN")
    assert local_failure.value.details["reason"] == reason

    with TestClient(app) as client:
        client.cookies.set(COOKIE, token)
        expected_pattern = "|".join(re.escape(value) for value in dict.fromkeys(expected))
        for language in ("en-IN", "hi-IN", "te-IN"):
            response = action(client, "subscriptions", review.analysis_id, language=language)
            assert response.status_code == 200
            result = response.json()
            assert re.findall(expected_pattern, result["text"]) == list(expected)
            assert "[PG" not in result["text"]
            if language == "hi-IN":
                assert not sdk.translations and not sdk.speech
                assert "तभी संभव है" in result["text"] and "सत्यापित नहीं हैं" in result["text"]
                assert action(client, "subscriptions", review.analysis_id, "listen", language=language,
                              text_id=result["text_id"]).content == MP3
                assert sdk.speech[0]["text"] == result["text"]
        assert [call["target_language_code"] for call in sdk.translations] == ["te-IN"]
        assert len(sdk.speech) == 1


@pytest.mark.parametrize("text", [
    "भाषा [PG0]", "भाषा [PG1] [PG0]", "भाषा [PG0] [PG1] [PG1]", "भाषा [PG0] [PG1] २%",
    "English [PG0] [PG1]", "भाषा [PG0] [PG1] [PG2]",
])
def test_invalid_translations_reject_changed_or_invented_facts(text):
    with pytest.raises(SarvamError):
        Source("Cost [PG0] on [PG1].", ("₹101.05", "2025-03-05")).translated(text, "hi-IN")


@pytest.mark.parametrize("failure,code,reason", [
    ("provider_rejection", "sarvam_upstream_error", "upstream"),
    ("missing_field", "sarvam_invalid_response", "missing_translated_text"),
    ("changed_marker", "sarvam_invalid_response", "placeholder_digit_format"),
    ("wrong_script", "sarvam_invalid_response", "missing_target_script"),
])
def test_hindi_failure_has_sanitized_diagnostic(mock_app, caplog, failure, code, reason):
    app, sdk = mock_app
    translate = sdk.translate

    class ProviderRejection(Exception):
        status_code = 400

    def translate_with_hindi_failure(**kwargs):
        if kwargs["target_language_code"] == "hi-IN":
            if failure == "provider_rejection":
                raise ProviderRejection("PRIVATE-UPSTREAM-BODY")
            if failure == "missing_field":
                return SimpleNamespace(unexpected_text="PRIVATE-UPSTREAM-BODY")
            result = translate(**kwargs)
            if failure == "changed_marker":
                result.translated_text = result.translated_text.replace("[PG0]", "[PG०]")
            else:
                result.translated_text = result.translated_text.replace("भाषा", "PRIVATE-UPSTREAM-BODY")
            return result
        return translate(**kwargs)

    sdk.translate = translate_with_hindi_failure
    with TestClient(app) as client:
        revision = client.post("/api/offers/recalculate", json=offers_payload()).json()["explanation_id"]
        response = action(client, "offers", revision, language="hi-IN")
        assert response.status_code == 502
        assert response.json()["error"]["code"] == code
        assert (response.json()["error"]["details"] or {}).get("reason", "upstream") == reason
        diagnostic = f"explanation translation failed language=hi-IN status=502 code={code} reason={reason}"
        assert diagnostic in caplog.text
        assert "PRIVATE-UPSTREAM-BODY" not in response.text + caplog.text
        assert revision not in caplog.text and "12000.12" not in caplog.text
        for language in ("en-IN", "te-IN"):
            result = action(client, "offers", revision, language=language).json()
            assert "₹12000.12" in result["text"]
            assert action(client, "offers", revision, "listen", language=language,
                          text_id=result["text_id"]).content == MP3


def test_concurrent_requests_share_work_and_cleared_result_is_discarded(mock_app):
    app, sdk = mock_app
    service = app.state.explanations
    started, waiting, release = Event(), Event(), Event()
    original = sdk.translate

    def delayed(**kwargs):
        started.set()
        assert release.wait(5)
        return original(**kwargs)

    sdk.translate = delayed
    handle = service.publish("offers", Source("Cost [PG0].", ("₹2.00",)))
    revision = service.pair("offers", handle)
    with ThreadPoolExecutor(2) as workers:
        first = workers.submit(service.explain, revision, "hi-IN")
        assert started.wait(5)
        shared, = service.pending.values()
        original_result = shared.result

        def await_shared(*args, **kwargs):
            waiting.set()
            return original_result(*args, **kwargs)

        shared.result = await_shared
        second = workers.submit(service.explain, revision, "hi-IN")
        assert waiting.wait(5)
        service.clear_pair("offers", handle)
        release.set()
        for pending in (first, second):
            with pytest.raises(ApiError, match="unavailable"):
                pending.result(timeout=5)
    assert len(sdk.translations) == 1 and not service.cache


def test_missing_sarvam_configuration_and_bounded_request():
    with TestClient(create_app(Settings())) as client:
        revision = client.post("/api/offers/recalculate", json=offers_payload()).json()["explanation_id"]
        assert action(client, "offers", revision).status_code == 200
        response = action(client, "offers", revision, language="hi-IN")
        assert response.json()["error"]["code"] == "sarvam_not_configured"
        assert action(client, "offers", revision, raw="PRIVATE" * 100).status_code == 413


def test_cache_lifetime_and_bounded_paid_attempts(mock_app, monkeypatch):
    app, sdk = mock_app
    now = 100
    monkeypatch.setattr(explanations, "monotonic", lambda: now)
    service = app.state.explanations
    handle = service.publish("offers", Source("Cost [PG0].", ("₹2.00",)))
    revision = service.pair("offers", handle)
    sdk.broken = True
    for _ in range(8):
        with pytest.raises(SarvamError):
            service.explain(revision, "hi-IN")
    with pytest.raises(ApiError) as limited:
        service.explain(revision, "hi-IN")
    assert limited.value.status_code == 429 and len(sdk.translations) == 8
    now += 60
    sdk.broken = False
    text = service.explain(revision, "hi-IN")
    now += explanations.CACHE_TTL
    with pytest.raises(ApiError) as stale:
        service.listen(revision, "hi-IN", explanations.text_id(text))
    assert stale.value.code == "explanation_required" and not sdk.speech
    assert service.explain(revision, "hi-IN") == text and len(sdk.translations) == 10
    now += explanations.REVIEW_TTL
    with pytest.raises(ApiError, match="unavailable"):
        service.pair("offers", handle)
