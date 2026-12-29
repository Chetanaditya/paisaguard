"""Consistent API error responses.

Every error leaving the API uses one envelope:
``{"error": {"code": ..., "message": ..., "details": ...}}``
Messages are generic by design — upstream exception text, credentials and
document content are never reflected to clients.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class ApiError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


class SarvamError(ApiError):
    """An upstream Sarvam failure, mapped to a safe client-facing error."""

    @classmethod
    def not_configured(cls) -> "SarvamError":
        return cls(
            503,
            "sarvam_not_configured",
            "Sarvam integration is not configured on the server.",
        )

    @classmethod
    def auth_failed(cls) -> "SarvamError":
        return cls(
            502,
            "sarvam_auth_failed",
            "The server could not authenticate with the upstream AI service. "
            "Check the configured API key.",
        )

    @classmethod
    def forbidden(cls) -> "SarvamError":
        return cls(
            502,
            "sarvam_forbidden",
            "The upstream AI service forbade this request. This is a permission "
            "or feature-access restriction on the current plan, not an "
            "authentication failure.",
        )

    @classmethod
    def credits_exhausted(cls) -> "SarvamError":
        return cls(
            502,
            "sarvam_credits_exhausted",
            "The upstream AI service reported insufficient credits.",
        )

    @classmethod
    def rate_limited(cls) -> "SarvamError":
        return cls(
            429,
            "sarvam_rate_limited",
            "The upstream AI service is rate limiting requests. Try again later.",
        )

    @classmethod
    def timeout(cls) -> "SarvamError":
        return cls(
            504,
            "sarvam_timeout",
            "The upstream AI service did not respond in time.",
        )

    @classmethod
    def poll_timeout(cls, job_id: str) -> "SarvamError":
        return cls(
            504,
            "sarvam_poll_timeout",
            "Document processing is still in progress. "
            "Poll the existing job instead of submitting the document again.",
            details={"job_id": job_id},
        )

    @classmethod
    def upstream(cls, message: str = "The upstream AI service returned an error.") -> "SarvamError":
        return cls(502, "sarvam_upstream_error", message)

    @classmethod
    def invalid_response(cls, *, reason: str | None = None) -> "SarvamError":
        return cls(
            502,
            "sarvam_invalid_response",
            "The upstream AI service returned a response that could not be understood.",
            details={"reason": reason} if reason else None,
        )


def _envelope(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details}}


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


async def api_error_handler(_request: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=_envelope(exc.code, exc.message, _jsonable(exc.details)),
    )


async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=_envelope(
            "validation_error",
            "The request did not pass validation.",
            None if request.app.state.settings.production else {"errors": _jsonable(exc.errors())},
        ),
    )


async def http_exception_handler(
    _request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    message = exc.detail if isinstance(exc.detail, str) else "Request failed."
    return JSONResponse(
        status_code=exc.status_code,
        content=_envelope(f"http_{exc.status_code}", message),
    )


async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    # Log only the exception type — never arguments, payloads or credentials.
    logger.error("unhandled error type=%s", type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content=_envelope("internal_error", "Internal server error."),
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, api_error_handler)
    app.add_exception_handler(RequestValidationError, validation_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
