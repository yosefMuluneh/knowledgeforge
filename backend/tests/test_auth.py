from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import settings
from app.database import get_session
from app.main import app


def test_google_start_uses_state_nonce_and_pkce(monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "client-id")
    monkeypatch.setattr(
        settings, "google_redirect_uri", "https://example.test/api/backend/auth/google/callback"
    )
    monkeypatch.setattr(settings, "session_secret", SecretStr("a" * 48))
    with TestClient(app) as client:
        response = client.get("/auth/google/start", follow_redirects=False)
    assert response.status_code == 302
    params = parse_qs(urlparse(response.headers["location"]).query)
    assert params["scope"] == ["openid email profile"]
    assert params["code_challenge_method"] == ["S256"]
    assert params["state"] and params["nonce"] and params["code_challenge"]
    assert "gmail" not in params["scope"][0].lower()
    assert "kf_oauth_state" in response.headers["set-cookie"]


def test_google_callback_rejects_missing_state_before_database_access(monkeypatch):
    monkeypatch.setattr(settings, "session_secret", SecretStr("a" * 48))
    with TestClient(app) as client:
        response = client.get("/auth/google/callback?code=abc&state=wrong")
    assert response.status_code == 400


def test_logout_returns_no_content_and_clears_session_cookie(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", False)
    app.dependency_overrides[get_session] = lambda: None
    try:
        with TestClient(app) as client:
            response = client.post("/auth/logout")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 204
    assert "kf_session=" in response.headers["set-cookie"]
