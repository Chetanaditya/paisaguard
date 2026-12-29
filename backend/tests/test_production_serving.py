from fastapi.testclient import TestClient
import pytest

from backend.app import main
from backend.app.config import Settings
from backend.app.subscriptions.models import Review


@pytest.fixture
def frontend_dist(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text('<div id="root"></div><script src="/assets/index-test.js"></script>')
    (dist / "private.txt").write_text("NOT_PUBLIC")
    (assets / "index-test.js").write_text("console.log('compiled')")
    (tmp_path / ".env").write_text("SARVAM_API_KEY=NOT_PUBLIC")
    (tmp_path / "uploads").mkdir()
    (tmp_path / "uploads" / "test.pdf").write_bytes(b"%PDF NOT_PUBLIC")
    monkeypatch.setattr(main, "FRONTEND_DIST", dist)
    return dist


def test_production_serves_entry_point_and_assets(frontend_dist):
    with TestClient(main.create_app(Settings(app_env="production"))) as client:
        for path in ("/", "/index.html", "/#/subscriptions"):
            response = client.get(path)
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/html")
            assert response.headers["cache-control"] == "no-cache"
            assert response.text == (frontend_dist / "index.html").read_text()
        assert client.head("/").content == b""
        assert client.get("/assets/index-test.js").text == "console.log('compiled')"


def test_production_keeps_api_errors_out_of_frontend(frontend_dist):
    settings = Settings(app_env="production", sarvam_api_key="NOT_PUBLIC")
    with TestClient(main.create_app(settings)) as client:
        health = client.get("/api/health")
        assert health.status_code == 200 and health.json()["sarvam_configured"]
        assert health.json()["environment"] == "production"
        for path in ("/api", "/api/unknown", "/assets/missing.js", "/.env", "/private.txt",
                     "/uploads/test.pdf", "/src/main.tsx", "/backend/app/main.py",
                     "/assets/%2e%2e/%2e%2e/.env"):
            response = client.get(path)
            assert response.status_code == 404, path
            assert response.json()["error"]["code"] == "http_404"
            assert "NOT_PUBLIC" not in response.text
        response = client.post("/api/health")
        assert response.status_code == 405 and response.json()["error"]["code"] == "http_405"
        invalid = client.post("/api/offers/recalculate", json={"offer_a": "NOT_PUBLIC"})
        assert invalid.status_code == 422 and invalid.json()["error"]["details"] is None
        assert "NOT_PUBLIC" not in invalid.text
        for operation in ("explain", "listen"):
            hindi = client.post("/api/offers/explanation", json={
                "revision": "a" * 32, "operation": operation, "language": "hi-IN",
            })
            assert hindi.status_code == 422
            assert hindi.json()["error"]["code"] == "explanation_language_unavailable"
        cross_origin = client.get("/api/health", headers={"Origin": "https://other.example"})
        assert "access-control-allow-origin" not in cross_origin.headers


def test_render_proxy_keeps_subscription_cookie_secure(frontend_dist, monkeypatch):
    app = main.create_app(Settings(app_env="production"))
    monkeypatch.setattr(app.state.subscription_service, "process",
                        lambda *args, **kwargs: Review(documents=(), complete=False))
    with TestClient(app) as client:
        response = client.post("/api/subscriptions/analyze", files={
            "files": ("test.pdf", b"%PDF-test", "application/pdf"),
        })
        assert response.status_code == 200
        cookie = response.headers["set-cookie"].lower()
        assert all(flag in cookie for flag in ("secure", "httponly", "samesite=strict", "path=/api/subscriptions"))
        review = client.post("https://testserver/api/subscriptions/explanation", json={
            "revision": "a" * 32, "operation": "explain", "language": "te-IN",
        })
        assert review.json()["error"]["code"] == "unknown_analysis"


def test_missing_build_fails_only_in_production(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "FRONTEND_DIST", tmp_path / "missing")
    with pytest.raises(RuntimeError, match="Compiled frontend is missing"):
        main.create_app(Settings(app_env="production"))
    with TestClient(main.create_app(Settings())) as client:
        assert client.get("/").status_code == 404
        assert client.get("/api/health").status_code == 200
