from __future__ import annotations

from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.app.config import Settings, get_settings
from backend.app.main import create_app
from backend.app.sarvam_client import SarvamGateway


class CountingCompletions:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, **kwargs: object) -> object:
        self.calls += 1
        raise AssertionError("LLM must not be called by startup/health")


class CountingDocAi:
    def __init__(self) -> None:
        self.calls = 0

    def parse(self, **kwargs: object) -> object:
        self.calls += 1
        raise AssertionError("Document AI parse must not be called by startup/health")

    def extract(self, **kwargs: object) -> object:
        self.calls += 1
        raise AssertionError("Document AI extract must not be called by startup/health")

    def get_status(self, job_id: str) -> object:
        self.calls += 1
        raise AssertionError("Document AI status must not be called by startup/health")


def _fake_client() -> SimpleNamespace:
    return SimpleNamespace(
        chat=SimpleNamespace(completions=CountingCompletions()),
        doc_ai=CountingDocAi(),
    )


def test_health_ok_and_local_only() -> None:
    settings = Settings.from_env()  # dummy key from conftest env
    fake = _fake_client()
    gateway = SarvamGateway(settings, client=fake)
    app = create_app(settings=settings, gateway=gateway)

    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "paisaguard-backend"
    assert body["sarvam_configured"] is True
    # Startup + health made zero external/Fake-Sarvam calls.
    assert fake.chat.completions.calls == 0
    assert fake.doc_ai.calls == 0


def test_health_reports_unconfigured_without_key(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    get_settings.cache_clear()
    settings = Settings.from_env()
    assert settings.sarvam_configured is False

    app = create_app(settings=settings, gateway=SarvamGateway(settings, client=_fake_client()))
    with TestClient(app) as client:
        body = client.get("/api/health").json()
    assert body["sarvam_configured"] is False
    get_settings.cache_clear()


def test_consistent_error_envelope_for_404_and_405() -> None:
    settings = Settings.from_env()
    app = create_app(settings=settings, gateway=SarvamGateway(settings, client=_fake_client()))
    with TestClient(app, raise_server_exceptions=False) as client:
        missing = client.get("/does-not-exist")
        wrong_method = client.post("/api/health", json={})

    for response, expected_status in ((missing, 404), (wrong_method, 405)):
        assert response.status_code == expected_status
        error = response.json()["error"]
        assert set(error.keys()) == {"code", "message", "details"}
        assert error["code"]
        assert error["message"]
