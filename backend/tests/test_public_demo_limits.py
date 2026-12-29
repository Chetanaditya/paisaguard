from __future__ import annotations

import base64
import json
import re
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.errors import ApiError
from backend.app.main import create_app
from backend.app.sarvam_client import SarvamGateway
from backend.app.subscriptions.models import Review

MP3 = b"ID3\x04mock-clip"
FIXTURES = Path(__file__).resolve().parents[2] / "audits/sarvam/fixtures"


class FakeTranslationSdk:
    def __init__(self) -> None:
        self.text = self.text_to_speech = self
        self.translate_calls = 0
        self.speech_calls = 0
        self.fail = False
        self.started: threading.Event | None = None
        self.release: threading.Event | None = None

    def translate(self, **kwargs):
        self.translate_calls += 1
        assert kwargs["request_options"]["max_retries"] == 0
        if self.started is not None:
            self.started.set()
            assert self.release is not None and self.release.wait(5)
        if self.fail:
            raise RuntimeError("PRIVATE-UPSTREAM-BODY")
        slots = re.findall(r"\[PG\d+\]", kwargs["input"])
        return SimpleNamespace(translated_text="వివరణ " + " ".join(slots))

    def convert(self, **kwargs):
        self.speech_calls += 1
        assert kwargs["request_options"]["max_retries"] == 0
        return SimpleNamespace(audios=[base64.b64encode(MP3).decode()])


class FakeOfferSdk:
    def __init__(self) -> None:
        self.doc_ai = self
        self.chat = SimpleNamespace(completions=self.completions)
        self.parse_calls = 0
        self.chat_calls = 0

    def parse(self, **kwargs):
        self.parse_calls += 1
        assert kwargs["request_options"]["max_retries"] == 0
        return SimpleNamespace(job_id=f"job-{self.parse_calls}", status="queued", run_id="run")

    def get_status(self, job_id):
        return SimpleNamespace(job_id=job_id, status="completed", phase=None, progress=None)

    def get_results(self, job_id, **kwargs):
        return SimpleNamespace(
            job_id=job_id, status="completed",
            documents=[{"pages": [{"blocks": [{"text": "Offer terms"}]}]}],
        )

    def completions(self, **kwargs):
        self.chat_calls += 1
        assert kwargs["request_options"]["max_retries"] == 0
        payload = json.dumps({
            "values": {}, "missing_fields": [], "ambiguous_fields": [],
        })
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=payload))]
        )


def explanation_payload(**fields):
    return {"revision": "a" * 32, "operation": "explain", **fields}


def offer_payload():
    return {
        "offer_a": {"description": "Same laptop", "monthly_emi": "1000", "installments": 12},
        "offer_b": {"description": "Same laptop", "monthly_emi": "1000", "installments": 12},
    }


def test_paid_budget_is_atomic_across_extraction_translation_and_tts() -> None:
    settings = Settings(sarvam_api_key="dummy", paid_budget_total_calls=3)
    sdk = FakeTranslationSdk()
    sdk.parse = lambda **kwargs: SimpleNamespace(job_id="job-1", status="queued")
    sdk.doc_ai = SimpleNamespace(parse=sdk.parse)
    sdk.chat = SimpleNamespace(completions=lambda **kwargs: SimpleNamespace())
    gateway = SarvamGateway(settings, client=sdk)

    gateway.translate_explanation("Cost [PG0].", "te-IN")
    gateway.speak_explanation("వివరణ", "te-IN")
    gateway.submit_parse_document(b"%PDF-test", "statement.pdf")
    with pytest.raises(ApiError) as limited:
        gateway.translate_explanation("Cost [PG0].", "te-IN")
    assert limited.value.status_code == 429
    assert limited.value.code == "paid_budget_exhausted"
    assert sdk.translate_calls == 1 and sdk.speech_calls == 1


def test_failed_paid_attempt_is_counted_and_not_retried() -> None:
    settings = Settings(sarvam_api_key="dummy", paid_budget_total_calls=1)
    sdk = FakeTranslationSdk()
    sdk.fail = True
    gateway = SarvamGateway(settings, client=sdk)
    with pytest.raises(ApiError) as failed:
        gateway.translate_explanation("Cost [PG0].", "te-IN")
    assert failed.value.status_code == 502
    with pytest.raises(ApiError) as limited:
        gateway.translate_explanation("Cost [PG0].", "te-IN")
    assert limited.value.code == "paid_budget_exhausted"
    assert sdk.translate_calls == 1


def test_global_paid_concurrency_is_bounded() -> None:
    settings = Settings(
        sarvam_api_key="dummy", paid_budget_total_calls=10, paid_max_concurrency=1,
    )
    sdk = FakeTranslationSdk()
    sdk.started, sdk.release = threading.Event(), threading.Event()
    gateway = SarvamGateway(settings, client=sdk)
    result: list[str] = []

    def first() -> None:
        result.append(gateway.translate_explanation("Cost [PG0].", "te-IN"))

    worker = threading.Thread(target=first)
    worker.start()
    try:
        assert sdk.started.wait(5)
        with pytest.raises(ApiError) as busy:
            gateway.translate_explanation("Cost [PG0].", "te-IN")
        assert busy.value.status_code == 429
        assert busy.value.code == "paid_concurrency_limit"
        assert sdk.translate_calls == 1
    finally:
        sdk.release.set()
        worker.join()
    assert result == ["వివరణ [PG0]"]
    assert gateway.translate_explanation("Cost [PG0].", "te-IN") == "వివరణ [PG0]"
    assert sdk.translate_calls == 2


def test_rate_limit_uses_forwarded_for_only_from_trusted_proxy() -> None:
    settings = Settings(
        sarvam_api_key="dummy",
        rate_limit_max_requests=2,
        paid_budget_total_calls=100,
        trusted_proxy_cidrs=["127.0.0.1/32"],
    )
    app = create_app(settings, SarvamGateway(settings, client=FakeTranslationSdk()))
    with TestClient(app, client=("203.0.113.9", 50000)) as untrusted:
        for spoof in ("198.51.100.1", "198.51.100.2", "198.51.100.3"):
            response = untrusted.post(
                "/api/offers/explanation", json=explanation_payload(),
                headers={"X-Forwarded-For": spoof},
            )
        assert response.status_code == 429
        assert response.json()["error"] == {
            "code": "rate_limit_exceeded",
            "message": "Too many requests. Please wait and try again.",
            "details": None,
        }
        assert untrusted.get("/api/health").status_code == 200
        assert untrusted.post("/api/offers/recalculate", json=offer_payload()).status_code == 200
        assert untrusted.post("/api/subscriptions/simulate", json={}).status_code != 429

    with TestClient(app, client=("127.0.0.1", 50000)) as trusted:
        for _ in range(2):
            assert trusted.post(
                "/api/offers/explanation", json=explanation_payload(),
                headers={"X-Forwarded-For": "198.51.100.1"},
            ).status_code == 404
        assert trusted.post(
            "/api/offers/explanation", json=explanation_payload(),
            headers={"X-Forwarded-For": "198.51.100.1"},
        ).status_code == 429
        assert trusted.post(
            "/api/offers/explanation", json=explanation_payload(),
            headers={"X-Forwarded-For": "198.51.100.2"},
        ).status_code == 404


def test_request_body_limit_rejects_chunked_and_content_length_before_parsing() -> None:
    settings = Settings(sarvam_api_key="dummy", max_request_bytes=2048)
    sdk = FakeOfferSdk()
    app = create_app(settings, SarvamGateway(settings, client=sdk))
    with TestClient(app) as client:
        sized = client.post(
            "/api/offers/analyze",
            content=b"x" * 4096,
            headers={"Content-Type": "multipart/form-data; boundary=x"},
        )
        assert sized.status_code == 413
        assert sized.json()["error"]["code"] == "request_too_large"
        chunked = client.post(
            "/api/offers/analyze",
            content=iter([b"x" * 512 for _ in range(8)]),
            headers={"Content-Type": "multipart/form-data; boundary=x"},
        )
        assert chunked.status_code == 413
        assert chunked.json()["error"]["code"] == "request_too_large"
    assert sdk.parse_calls == 0 and sdk.chat_calls == 0


def test_three_statement_upload_passes_default_body_limit(monkeypatch) -> None:
    settings = Settings(sarvam_api_key="dummy")
    app = create_app(settings, SarvamGateway(settings, client=FakeTranslationSdk()))
    monkeypatch.setattr(
        app.state.subscription_service, "process",
        lambda *args, **kwargs: Review(documents=(), complete=False),
    )
    pdfs = sorted(FIXTURES.glob("fixture_c_subscription_*.pdf"))[:3]
    assert len(pdfs) == 3
    with TestClient(app) as client:
        response = client.post("/api/subscriptions/analyze", files=[
            ("files", (f"statement-{i}.pdf", path.read_bytes(), "application/pdf"))
            for i, path in enumerate(pdfs)
        ])
    assert response.status_code == 200


def test_cached_and_idempotent_responses_do_not_spend_budget() -> None:
    settings = Settings(sarvam_api_key="dummy", paid_budget_total_calls=4)
    sdk = FakeOfferSdk()
    app = create_app(settings, SarvamGateway(settings, client=sdk))
    with TestClient(app) as client:
        files = {
            "file_a": ("offer-a.pdf", b"%PDF-offer-a", "application/pdf"),
            "file_b": ("offer-b.pdf", b"%PDF-offer-b", "application/pdf"),
        }
        first = client.post("/api/offers/analyze", files=files, data={"submission_id": "same"})
        assert first.status_code == 200
        assert sdk.parse_calls == 2 and sdk.chat_calls == 2
        duplicate = client.post("/api/offers/analyze", files=files, data={"submission_id": "same"})
        assert duplicate.status_code == 200
        assert duplicate.json()["comparison"] == first.json()["comparison"]
        assert duplicate.json()["offer_a"] == first.json()["offer_a"]
        cached = client.post("/api/offers/analyze", files=files, data={"submission_id": "other"})
        assert cached.status_code == 200
        assert sdk.parse_calls == 2 and sdk.chat_calls == 2
        assert client.get("/api/health").status_code == 200
        assert client.post("/api/offers/recalculate", json=offer_payload()).status_code == 200
        limited = client.post(
            "/api/offers/analyze",
            files={
                "file_a": ("offer-c.pdf", b"%PDF-offer-c", "application/pdf"),
                "file_b": ("offer-d.pdf", b"%PDF-offer-d", "application/pdf"),
            },
        )
        assert limited.status_code == 429
        assert limited.json()["error"]["code"] == "paid_budget_exhausted"


def test_cached_explanation_does_not_spend_new_allowance() -> None:
    settings = Settings(sarvam_api_key="dummy", paid_budget_total_calls=1)
    sdk = FakeTranslationSdk()
    app = create_app(settings, SarvamGateway(settings, client=sdk))
    with TestClient(app) as client:
        revision = client.post("/api/offers/recalculate", json=offer_payload()).json()["explanation_id"]
        first = client.post("/api/offers/explanation", json={
            "revision": revision, "operation": "explain", "language": "te-IN",
        })
        assert first.status_code == 200
        cached = client.post("/api/offers/explanation", json={
            "revision": revision, "operation": "explain", "language": "te-IN",
        })
        assert cached.status_code == 200 and cached.json() == first.json()
        assert sdk.translate_calls == 1
        audio = client.post("/api/offers/explanation", json={
            "revision": revision, "operation": "listen", "language": "te-IN",
            "text_id": first.json()["text_id"],
        })
        assert audio.status_code == 429
        assert audio.json()["error"]["code"] == "paid_budget_exhausted"


def test_config_env_parsing_and_invalid_trusted_proxy(monkeypatch) -> None:
    monkeypatch.setenv("PAID_BUDGET_TOTAL_CALLS", "7")
    monkeypatch.setenv("PAID_BUDGET_WINDOW_CALLS", "3")
    monkeypatch.setenv("PAID_MAX_CONCURRENCY", "1")
    monkeypatch.setenv("RATE_LIMIT_MAX_REQUESTS", "9")
    monkeypatch.setenv("MAX_REQUEST_BYTES", "4096")
    monkeypatch.setenv("TRUSTED_PROXY_CIDRS", "127.0.0.1/32, 10.0.0.0/8")
    settings = Settings.from_env()
    assert settings.paid_budget_total_calls == 7
    assert settings.paid_budget_window_calls == 3
    assert settings.paid_max_concurrency == 1
    assert settings.rate_limit_max_requests == 9
    assert settings.max_request_bytes == 4096
    assert settings.trusted_proxy_cidrs == ["127.0.0.1/32", "10.0.0.0/8"]
    with pytest.raises(Exception):
        Settings(trusted_proxy_cidrs=["not-a-cidr"])
