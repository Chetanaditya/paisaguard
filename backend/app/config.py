"""Environment-based backend configuration.

Reads the repository-root ``.env`` file (real environment variables take
precedence). The Sarvam API key is held as a ``SecretStr`` so it can never
be printed, logged, or serialised by accident.
"""

from __future__ import annotations

import ipaddress
import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from pydantic import BaseModel, Field, SecretStr, field_validator

REPO_ROOT = Path(__file__).resolve().parents[2]

_env_loaded = False


def _load_root_env() -> None:
    global _env_loaded
    if not _env_loaded:
        # override=False: variables already set in the real environment win.
        load_dotenv(REPO_ROOT / ".env", override=False)
        _env_loaded = True


class Settings(BaseModel):
    sarvam_api_key: SecretStr = SecretStr("")
    sarvam_llm_model: str = "sarvam-105b"
    sarvam_timeout_s: Annotated[float, Field(gt=0, le=300)] = 60.0
    # Bounded Document AI polling: total wait <= interval * attempts.
    docai_poll_interval_s: Annotated[float, Field(ge=0.1, le=120)] = 5.0
    docai_poll_max_attempts: Annotated[int, Field(ge=1, le=120)] = 12
    llm_max_tokens_default: Annotated[int, Field(ge=64, le=4096)] = 512
    max_upload_bytes: Annotated[int, Field(ge=1024, le=52_428_800)] = 10 * 1024 * 1024
    max_request_bytes: Annotated[int, Field(ge=1024, le=67_108_864)] = 32 * 1024 * 1024
    max_evidence_chars: Annotated[int, Field(ge=1000, le=100_000)] = 12_000
    paid_budget_total_calls: Annotated[int, Field(ge=0, le=100_000)] = 100
    paid_budget_window_calls: Annotated[int, Field(ge=0, le=10_000)] = 30
    paid_budget_window_seconds: Annotated[float, Field(gt=0, le=3600)] = 60.0
    paid_max_concurrency: Annotated[int, Field(ge=1, le=32)] = 2
    rate_limit_max_requests: Annotated[int, Field(ge=1, le=100_000)] = 60
    rate_limit_window_seconds: Annotated[float, Field(gt=0, le=3600)] = 60.0
    trusted_proxy_cidrs: list[str] = Field(
        default_factory=lambda: ["127.0.0.1/32", "::1/128"]
    )
    app_env: str = "development"
    cors_origins: list[str] = Field(
        default_factory=lambda data: [] if data["app_env"] == "production" else [
            "http://localhost:5173", "http://127.0.0.1:5173",
        ]
    )
    log_level: str = "INFO"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_cors(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("trusted_proxy_cidrs", mode="before")
    @classmethod
    def _split_trusted_proxies(cls, value: object) -> object:
        if isinstance(value, str):
            value = [entry.strip() for entry in value.split(",") if entry.strip()]
        if isinstance(value, list):
            for entry in value:
                ipaddress.ip_network(str(entry), strict=False)
        return value

    @property
    def sarvam_configured(self) -> bool:
        """True when a key is present. Never exposes the key itself."""
        return bool(self.sarvam_api_key.get_secret_value())

    @property
    def production(self) -> bool:
        return self.app_env == "production"

    @classmethod
    def from_env(cls) -> "Settings":
        _load_root_env()
        env = os.environ
        values: dict[str, object] = {}
        if env.get("SARVAM_API_KEY"):
            values["sarvam_api_key"] = env["SARVAM_API_KEY"]
        if env.get("SARVAM_LLM_MODEL"):
            values["sarvam_llm_model"] = env["SARVAM_LLM_MODEL"]
        if env.get("SARVAM_TIMEOUT_S"):
            values["sarvam_timeout_s"] = float(env["SARVAM_TIMEOUT_S"])
        if env.get("DOCAI_POLL_INTERVAL_S"):
            values["docai_poll_interval_s"] = float(env["DOCAI_POLL_INTERVAL_S"])
        if env.get("DOCAI_POLL_MAX_ATTEMPTS"):
            values["docai_poll_max_attempts"] = int(env["DOCAI_POLL_MAX_ATTEMPTS"])
        if env.get("LLM_MAX_TOKENS_DEFAULT"):
            values["llm_max_tokens_default"] = int(env["LLM_MAX_TOKENS_DEFAULT"])
        if env.get("MAX_UPLOAD_BYTES"):
            values["max_upload_bytes"] = int(env["MAX_UPLOAD_BYTES"])
        if env.get("MAX_REQUEST_BYTES"):
            values["max_request_bytes"] = int(env["MAX_REQUEST_BYTES"])
        if env.get("MAX_EVIDENCE_CHARS"):
            values["max_evidence_chars"] = int(env["MAX_EVIDENCE_CHARS"])
        if env.get("PAID_BUDGET_TOTAL_CALLS"):
            values["paid_budget_total_calls"] = int(env["PAID_BUDGET_TOTAL_CALLS"])
        if env.get("PAID_BUDGET_WINDOW_CALLS"):
            values["paid_budget_window_calls"] = int(env["PAID_BUDGET_WINDOW_CALLS"])
        if env.get("PAID_BUDGET_WINDOW_SECONDS"):
            values["paid_budget_window_seconds"] = float(env["PAID_BUDGET_WINDOW_SECONDS"])
        if env.get("PAID_MAX_CONCURRENCY"):
            values["paid_max_concurrency"] = int(env["PAID_MAX_CONCURRENCY"])
        if env.get("RATE_LIMIT_MAX_REQUESTS"):
            values["rate_limit_max_requests"] = int(env["RATE_LIMIT_MAX_REQUESTS"])
        if env.get("RATE_LIMIT_WINDOW_SECONDS"):
            values["rate_limit_window_seconds"] = float(env["RATE_LIMIT_WINDOW_SECONDS"])
        if "TRUSTED_PROXY_CIDRS" in env:
            values["trusted_proxy_cidrs"] = env["TRUSTED_PROXY_CIDRS"]
        if "CORS_ORIGINS" in env:
            values["cors_origins"] = env["CORS_ORIGINS"]
        if env.get("APP_ENV"):
            values["app_env"] = env["APP_ENV"]
        if env.get("LOG_LEVEL"):
            values["log_level"] = env["LOG_LEVEL"]
        return cls(**values)  # type: ignore[arg-type]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_env()
