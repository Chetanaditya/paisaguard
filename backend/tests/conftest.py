"""Shared test guards.

Automated tests must never consume Sarvam credits. Two autouse fixtures
enforce this:
- outbound sockets are blocked (any accidental live HTTP call fails loudly);
- constructing the real Sarvam SDK client raises AssertionError, so tests
  can only exercise the gateway through injected fake clients.
"""

from __future__ import annotations

import socket
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root

from backend.app import sarvam_client  # noqa: E402
from backend.app.config import get_settings  # noqa: E402


@pytest.fixture(autouse=True)
def _block_live_sarvam(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    # A dummy key: presence checks pass, but it is never sent anywhere.
    monkeypatch.setenv("SARVAM_API_KEY", "test-dummy-key-not-real")
    get_settings.cache_clear()

    def _blocked_connect(*args: object, **kwargs: object) -> None:
        raise AssertionError(
            "Outbound network access is forbidden in tests: "
            "live Sarvam calls must never run automatically."
        )

    real_connect = socket.socket.connect
    real_getaddrinfo = socket.getaddrinfo
    loopback_hosts = {None, "localhost", "127.0.0.1", "::1"}

    def _is_loopback(address: object) -> bool:
        if isinstance(address, tuple) and address:
            host = address[0]
            return host in loopback_hosts or (
                isinstance(host, str) and host.startswith("127.")
            )
        return False

    def _guarded_getaddrinfo(host: object, *args: object, **kwargs: object) -> object:
        # Remote hostnames (e.g. api.sarvam.ai) can never resolve in tests.
        # Loopback stays available for the in-process test client transport.
        if host not in loopback_hosts:
            raise AssertionError(
                "DNS resolution is forbidden in tests: "
                "live Sarvam calls must never run automatically."
            )
        return real_getaddrinfo(host, *args, **kwargs)  # type: ignore[return-value]

    def _blocked_socket_connect(self: socket.socket, *args: object, **kwargs: object) -> object:
        address = args[0] if args else kwargs.get("address")
        if self.family in (socket.AF_INET, socket.AF_INET6) and not _is_loopback(address):
            raise AssertionError(
                "Outbound network access is forbidden in tests: "
                "live Sarvam calls must never run automatically."
            )
        return real_connect(self, *args, **kwargs)  # type: ignore[return-value]

    monkeypatch.setattr(socket, "create_connection", _blocked_connect)
    monkeypatch.setattr(socket, "getaddrinfo", _guarded_getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", _blocked_socket_connect)

    def _no_real_client(settings: object) -> None:
        raise AssertionError(
            "Real Sarvam SDK client construction is forbidden in tests; "
            "inject a fake client into SarvamGateway instead."
        )

    monkeypatch.setattr(sarvam_client, "build_sdk_client", _no_real_client)
    yield
    get_settings.cache_clear()
