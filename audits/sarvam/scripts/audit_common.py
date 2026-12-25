"""Shared helpers for the Sarvam API feasibility audit.

Provides:
- API key loading from environment (.env) without ever printing the value.
- Timed API call wrapper with bounded timeout and retry cap.
- Result record schema (PASS / FAIL / BLOCKED / NOT TESTED).
- Redaction of credentials/headers in logs and evidence files.
- Evidence directory management under audits/sarvam/evidence/.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from dotenv import load_dotenv

AUDIT_ROOT = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = AUDIT_ROOT / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

MAX_RETRIES = 1
REQUEST_TIMEOUT_S = 60


class AuditBlocked(Exception):
    """Raised when a test cannot proceed (auth, quota, rate limit, missing audio)."""


def load_api_key() -> str:
    """Load SARVAM_API_KEY from environment without exposing its value.

    Returns the key string. Raises AuditBlocked if missing.
    """
    load_dotenv()
    key = os.getenv("SARVAM_API_KEY")
    if not key:
        raise AuditBlocked("SARVAM_API_KEY not set in environment/.env")
    return key


def redact_key(value: Optional[str]) -> str:
    """Return a redacted form of an API key for logging/evidence."""
    if not value:
        return "<unset>"
    if len(value) <= 4:
        return "****"
    return value[:2] + "****" + value[-2:]


@dataclass
class ApiCall:
    """Record of a single API call attempt."""

    test_id: str
    product: str
    model: str
    input_fixture: str
    latency_s: Optional[float] = None
    request_payload_redacted: Optional[dict] = None
    response: Optional[Any] = None
    error: Optional[str] = None
    error_type: Optional[str] = None
    status_code: Optional[int] = None
    classified: str = "NOT TESTED"
    notes: str = ""
    raw_evidence_file: Optional[str] = None

    def to_dict(self) -> dict:
        d = asdict(self)
        # Never persist the raw API key if accidentally captured.
        if d.get("request_payload_redacted"):
            d["request_payload_redacted"] = _redact_obj(d["request_payload_redacted"])
        return d


def _redact_obj(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _redact_val(k, v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact_obj(i) for i in obj]
    return obj


def _redact_val(k: str, v: Any) -> Any:
    kl = k.lower()
    if any(s in kl for s in ("key", "token", "secret", "authorization", "api-subscription-key")):
        return redact_key(str(v)) if isinstance(v, str) else "<redacted>"
    return v


def timed_call(fn: Callable[[], Any], test_id: str, product: str, model: str,
               input_fixture: str, request_payload_redacted: Optional[dict] = None) -> ApiCall:
    """Execute fn, time it, capture result/error, return an ApiCall record."""
    start = time.perf_counter()
    record = ApiCall(
        test_id=test_id, product=product, model=model, input_fixture=input_fixture,
        request_payload_redacted=request_payload_redacted,
    )
    try:
        result = fn()
        record.latency_s = round(time.perf_counter() - start, 4)
        record.response = result
        record.classified = "PASS"
        record.notes = "Live API call succeeded."
    except AuditBlocked as e:
        record.latency_s = round(time.perf_counter() - start, 4)
        record.error = str(e)
        record.error_type = "AuditBlocked"
        record.classified = "BLOCKED"
        record.notes = "Test blocked before/during live API call."
    except Exception as e:  # noqa: BLE001 - capture all transport/auth/quota errors
        record.latency_s = round(time.perf_counter() - start, 4)
        record.error = f"{type(e).__name__}: {e}"
        record.error_type = type(e).__name__
        status = getattr(e, "status_code", None) or getattr(e, "status", None)
        record.status_code = int(status) if status is not None else None
        if record.status_code in (401, 403):
            record.classified = "BLOCKED"
            record.notes = "Authentication failure; stopping further calls of this product."
        elif record.status_code == 402:
            record.classified = "BLOCKED"
            record.notes = "Credits exhausted."
        elif record.status_code == 429:
            record.classified = "BLOCKED"
            record.notes = "Rate limit exceeded."
        else:
            record.classified = "FAIL"
            record.notes = "Live API call raised an exception."
    return record


def save_evidence(name: str, payload: Any) -> str:
    """Write a sanitized evidence payload to JSON and return the relative path."""
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    path = EVIDENCE_DIR / f"{name}.json"
    text = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
    path.write_text(text, encoding="utf-8")
    return str(path.relative_to(AUDIT_ROOT))


def write_records(records: list[ApiCall], name: str = "audit_results.json") -> str:
    """Persist all ApiCall records as a JSON list (sanitized evidence)."""
    data = [r.to_dict() for r in records]
    return save_evidence(name, data)


def classification_counts(records: list[ApiCall]) -> dict[str, int]:
    counts = {"PASS": 0, "FAIL": 0, "BLOCKED": 0, "NOT TESTED": 0}
    for r in records:
        counts[r.classified] = counts.get(r.classified, 0) + 1
    return counts
