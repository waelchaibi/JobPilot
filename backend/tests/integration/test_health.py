def test_health(client) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready(client) -> None:
    response = client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_root_health_is_not_exposed(client) -> None:
    response = client.get("/health")
    assert response.status_code == 404


def test_ai_health_reports_provider_without_secrets(client) -> None:
    response = client.get("/api/v1/health/ai")
    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "fixture"
    assert body["model"]
    dumped = str(body).lower()
    assert "api_key" not in dumped
    assert "xai_api_key" not in dumped
    assert "sk-" not in dumped
