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


def test_ai_health_reports_ollama_without_secrets(client, monkeypatch) -> None:
    from app.ai.providers.factory import set_llm_provider_override
    from app.ai.providers.ollama_provider import OllamaProvider
    from app.config import get_settings

    set_llm_provider_override(None)
    monkeypatch.setenv("AI_PROVIDER", "ollama")
    monkeypatch.setenv("AI_MODEL", "llama3.2")
    get_settings.cache_clear()

    def fake_probe(self, timeout_seconds: float = 8) -> dict:
        return {
            "reachable": True,
            "configured": True,
            "error_kind": None,
            "detail": None,
        }

    monkeypatch.setattr(OllamaProvider, "probe", fake_probe)
    response = client.get("/api/v1/health/ai")
    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "ollama"
    assert body["model"] == "llama3.2"
    dumped = str(body).lower()
    assert "api_key" not in dumped
    assert "secret" not in dumped
    get_settings.cache_clear()
    set_llm_provider_override(None)
