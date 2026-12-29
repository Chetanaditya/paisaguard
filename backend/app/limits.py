"""Public-demo safeguards: paid-operation budgets, concurrency, rate and body limits.

All state is process-local and resets on restart. Counts are operation limits,
not monetary caps.
"""

from __future__ import annotations

import ipaddress
import json
from collections import OrderedDict, deque
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock
from time import monotonic

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .config import Settings
from .errors import ApiError

PAID_PATHS = frozenset({
    "/api/offers/analyze",
    "/api/bills/analyze",
    "/api/subscriptions/analyze",
    "/api/offers/explanation",
    "/api/bills/explanation",
    "/api/subscriptions/explanation",
})


class PaidOperationGuard:
    """Atomic service-wide paid-call budgets and bounded global concurrency."""

    def __init__(self, settings: Settings) -> None:
        self.max_total = settings.paid_budget_total_calls
        self.max_window = settings.paid_budget_window_calls
        self.window_s = settings.paid_budget_window_seconds
        self.max_concurrency = settings.paid_max_concurrency
        self.lock = Lock()
        self.total = 0
        self.calls: deque[float] = deque()
        self.active = 0

    @contextmanager
    def paid(self, operation: str) -> Iterator[None]:
        del operation  # Operation names are intentionally not logged with call data.
        with self.lock:
            now = monotonic()
            while self.calls and self.calls[0] <= now - self.window_s:
                self.calls.popleft()
            if self.total >= self.max_total or len(self.calls) >= self.max_window:
                raise ApiError(
                    429,
                    "paid_budget_exhausted",
                    "The demo's AI usage budget has been reached. Try again later.",
                )
            if self.active >= self.max_concurrency:
                raise ApiError(
                    429,
                    "paid_concurrency_limit",
                    "The demo is handling too many AI requests. Try again shortly.",
                )
            # Failed attempts stay counted; allowances are reserved before calling out.
            self.total += 1
            self.calls.append(now)
            self.active += 1
        try:
            yield
        finally:
            with self.lock:
                self.active -= 1


class ClientRateLimiter:
    """Sliding-window per-client limiter in process memory."""

    def __init__(self, max_requests: int, window_seconds: float, max_clients: int = 4096) -> None:
        self.max_requests = max_requests
        self.window_s = window_seconds
        self.max_clients = max_clients
        self.lock = Lock()
        self.clients: OrderedDict[str, deque[float]] = OrderedDict()

    def allow(self, client: str) -> bool:
        now = monotonic()
        with self.lock:
            calls = self.clients.get(client)
            if calls is not None:
                while calls and calls[0] <= now - self.window_s:
                    calls.popleft()
            else:
                if len(self.clients) >= self.max_clients:
                    self.clients.popitem(last=False)
                calls = self.clients[client] = deque()
            if len(calls) >= self.max_requests:
                self.clients.move_to_end(client)
                return False
            calls.append(now)
            self.clients.move_to_end(client)
            return True


def _trusted_networks(settings: Settings) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for raw in settings.trusted_proxy_cidrs:
        try:
            networks.append(ipaddress.ip_network(raw, strict=False))
        except ValueError:
            continue
    return tuple(networks)


def _parse_ip(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        return None


def _is_trusted(address: ipaddress.IPv4Address | ipaddress.IPv6Address,
                networks: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]) -> bool:
    return any(address.version == network.version and address in network for network in networks)


def client_address(scope: Scope, trusted: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]) -> str:
    """Return the client identity, honoring X-Forwarded-For only from trusted peers."""
    client = scope.get("client")
    peer = str(client[0]) if client and client[0] else "unknown"
    peer_ip = _parse_ip(peer)
    if peer_ip is None or not _is_trusted(peer_ip, trusted):
        return peer
    forwarded = Headers(scope=scope).get("x-forwarded-for", "")
    chain = [part.strip() for part in forwarded.split(",") if part.strip()]
    parsed = [(raw, _parse_ip(raw)) for raw in chain]
    for _raw, address in reversed(parsed):
        if address is not None and not _is_trusted(address, trusted):
            return str(address)
    for raw, address in parsed:
        if address is not None:
            return str(address)
    return peer


def _envelope(code: str, message: str) -> bytes:
    return json.dumps({"error": {"code": code, "message": message, "details": None}}).encode()


class PublicDemoMiddleware:
    """Reference-counted body guard plus per-client rate limiting for paid routes."""

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.max_body_bytes = settings.max_request_bytes
        self.trusted = _trusted_networks(settings)
        self.rate_limiter = ClientRateLimiter(
            settings.rate_limit_max_requests,
            settings.rate_limit_window_seconds,
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        method = scope.get("method", "GET")
        if method == "POST" and path in PAID_PATHS:
            client = client_address(scope, self.trusted)
            if not self.rate_limiter.allow(client):
                await self._reject(
                    send, 429, "rate_limit_exceeded",
                    "Too many requests. Please wait and try again.",
                )
                return

        headers = Headers(scope=scope)
        content_length = headers.get("content-length")
        if content_length is not None:
            try:
                length = int(content_length)
            except ValueError:
                length = None
            if length is not None and length > self.max_body_bytes:
                await self._reject(
                    send, 413, "request_too_large", "Request body exceeds the maximum allowed size."
                )
                return

        if method not in {"POST", "PUT", "PATCH", "DELETE"}:
            await self.app(scope, receive, send)
            return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > self.max_body_bytes:
                await self._reject(
                    send, 413, "request_too_large", "Request body exceeds the maximum allowed size."
                )
                return
            body.extend(chunk)
            if not message.get("more_body", False):
                break

        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)

    @staticmethod
    async def _reject(send: Send, status: int, code: str, message: str) -> None:
        body = _envelope(code, message)
        reason = {413: "Payload Too Large", 429: "Too Many Requests"}.get(status, "Error")
        await send({
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (b"cache-control", b"no-store"),
            ],
        })
        await send({"type": "http.response.body", "body": body})
