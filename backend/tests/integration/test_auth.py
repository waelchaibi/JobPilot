import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app
from app.modules.auth.rate_limit import reset_rate_limit
from app.modules.auth.service import reset_runtime_password_hash


@pytest.fixture
def auth_client(monkeypatch) -> TestClient:
    reset_rate_limit()
    reset_runtime_password_hash()
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_USERNAME", "owner")
    monkeypatch.setenv("AUTH_PASSWORD", "correct-horse")
    monkeypatch.setenv("AUTH_SESSION_SECRET", "integration-session-secret-32chars")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    get_settings.cache_clear()
    application = create_app()
    with TestClient(application) as client:
        yield client
    get_settings.cache_clear()
    reset_runtime_password_hash()
    reset_rate_limit()


def test_health_stays_public_when_auth_is_enabled(auth_client: TestClient) -> None:
    response = auth_client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_protected_route_requires_sign_in(auth_client: TestClient) -> None:
    response = auth_client.get("/api/v1/profile")
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "AUTH_REQUIRED"


def test_status_reports_signed_out_until_login(auth_client: TestClient) -> None:
    status = auth_client.get("/api/v1/auth/status")
    assert status.status_code == 200
    assert status.json() == {
        "auth_required": True,
        "authenticated": False,
        "username": None,
    }

    failed = auth_client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "wrong-password"},
    )
    assert failed.status_code == 401

    login = auth_client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "correct-horse"},
    )
    assert login.status_code == 200
    assert login.json()["authenticated"] is True
    assert "jobpilot_session" in login.cookies

    profile = auth_client.get("/api/v1/profile")
    assert profile.status_code == 200

    logout = auth_client.post("/api/v1/auth/logout")
    assert logout.status_code == 200
    assert logout.json()["authenticated"] is False
    blocked = auth_client.get("/api/v1/jobs")
    assert blocked.status_code == 401


def test_development_stack_stays_open_without_auth(client: TestClient) -> None:
    status = client.get("/api/v1/auth/status")
    assert status.status_code == 200
    assert status.json()["auth_required"] is False
    profile = client.get("/api/v1/profile")
    assert profile.status_code == 200
