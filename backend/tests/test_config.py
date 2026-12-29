from __future__ import annotations

import pytest

from backend.app.config import Settings, get_settings


def test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "APP_ENV",
        "SARVAM_LLM_MODEL",
        "SARVAM_TIMEOUT_S",
        "CORS_ORIGINS",
        "DOCAI_POLL_INTERVAL_S",
        "DOCAI_POLL_MAX_ATTEMPTS",
    ):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    settings = Settings.from_env()
    assert settings.sarvam_llm_model == "sarvam-105b"
    assert settings.sarvam_timeout_s == 60.0
    assert settings.cors_origins == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    get_settings.cache_clear()


def test_env_overrides_and_cors_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SARVAM_LLM_MODEL", "sarvam-105b-conversations")
    monkeypatch.setenv("SARVAM_TIMEOUT_S", "30")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173, http://127.0.0.1:5173")
    get_settings.cache_clear()
    settings = Settings.from_env()
    assert settings.sarvam_llm_model == "sarvam-105b-conversations"
    assert settings.sarvam_timeout_s == 30.0
    assert settings.cors_origins == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    get_settings.cache_clear()


def test_api_key_is_secret_and_never_rendered() -> None:
    settings = Settings(sarvam_api_key="super-secret-test-value")
    assert settings.sarvam_api_key.get_secret_value() == "super-secret-test-value"
    assert "super-secret-test-value" not in repr(settings)
    assert "super-secret-test-value" not in str(settings)
    assert settings.sarvam_configured is True
    assert Settings().sarvam_configured is False


def test_production_defaults_to_same_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    settings = Settings.from_env()
    assert settings.production
    assert settings.cors_origins == []

    monkeypatch.setenv("CORS_ORIGINS", "https://example.test")
    assert Settings.from_env().cors_origins == ["https://example.test"]


def test_invalid_timeout_rejected() -> None:
    with pytest.raises(Exception):
        Settings(sarvam_timeout_s=0)
    with pytest.raises(Exception):
        Settings(sarvam_timeout_s=10_000)
