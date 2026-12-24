import json
import os

import httpx
import pytest

from app.ai.cv_extraction.schema import CvExtractionResult
from app.ai.providers.base import LLMProviderError, StructuredGenerationRequest
from app.ai.providers.factory import (
    describe_ai_provider,
    get_llm_provider,
    set_llm_provider_override,
)
from app.ai.providers.xai_provider import XAIProvider
from app.config import get_settings


def _request(
    schema=CvExtractionResult, purpose: str = "extract_cv_facts"
) -> StructuredGenerationRequest:
    return StructuredGenerationRequest(
        system_prompt="sys",
        user_prompt="user",
        schema=schema,
        timeout_seconds=1,
        untrusted_text="CV text",
        purpose=purpose,
    )


def _provider(handler, **kwargs) -> XAIProvider:
    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    return XAIProvider(
        api_key=kwargs.get("api_key", "test-key"),
        model=kwargs.get("model", "grok-4.7"),
        base_url="https://api.x.ai/v1",
        max_retries=kwargs.get("max_retries", 0),
        client=client,
    )


def test_xai_provider_requires_api_key() -> None:
    provider = XAIProvider(api_key=None, model="grok-4.7", base_url="https://api.x.ai/v1")
    with pytest.raises(LLMProviderError) as exc:
        provider.generate_structured(_request())
    assert exc.value.code == "PROVIDER_NOT_CONFIGURED"


def test_xai_provider_parses_structured_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        assert "Bearer test-key" in request.headers["Authorization"]
        body = json.loads(request.content)
        assert body["model"] == "grok-4.7"
        assert body["response_format"]["type"] == "json_schema"
        return httpx.Response(
            200,
            json={
                "model": "grok-4.7",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "full_name": "Camille Martin",
                                    "skills": ["Python"],
                                    "experience": [],
                                    "education": [],
                                    "languages": ["Français"],
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
            },
        )

    generation = _provider(handler).generate_structured(_request())
    assert generation.data["full_name"] == "Camille Martin"
    assert generation.model_name == "grok-4.7"
    assert generation.usage.total_tokens == 30


def test_xai_auth_failure_is_configuration_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "invalid api key"})

    with pytest.raises(LLMProviderError) as exc:
        _provider(handler).generate_structured(_request())
    assert exc.value.code == "PROVIDER_AUTH_FAILED"


def test_xai_timeout_is_reported() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timed out")

    with pytest.raises(LLMProviderError) as exc:
        _provider(handler).generate_structured(_request())
    assert exc.value.code == "PROVIDER_TIMEOUT"


def test_xai_rate_limit_is_reported() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "rate limited"}, headers={"Retry-After": "0"})

    with pytest.raises(LLMProviderError) as exc:
        _provider(handler).generate_structured(_request())
    assert exc.value.code == "PROVIDER_RATE_LIMITED"


def test_xai_unavailable_model_is_configuration_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "model not found"})

    with pytest.raises(LLMProviderError) as exc:
        _provider(handler, model="missing-model").generate_structured(_request())
    assert exc.value.code == "PROVIDER_MODEL_UNAVAILABLE"
    assert "missing-model" in exc.value.message


def test_xai_invalid_json_is_rejected() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "not-json"}}]},
        )

    with pytest.raises(LLMProviderError) as exc:
        _provider(handler).generate_structured(_request())
    assert exc.value.code == "PROVIDER_INVALID_JSON"


def test_factory_selects_xai_without_falling_back(monkeypatch: pytest.MonkeyPatch) -> None:
    set_llm_provider_override(None)
    get_settings.cache_clear()
    monkeypatch.setenv("AI_PROVIDER", "xai")
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    get_settings.cache_clear()
    provider = get_llm_provider()
    assert provider.name == "xai"
    with pytest.raises(LLMProviderError) as exc:
        provider.generate_structured(_request())
    assert exc.value.code == "PROVIDER_NOT_CONFIGURED"
    get_settings.cache_clear()
    set_llm_provider_override(None)


def test_missing_xai_key_is_not_fixture_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    set_llm_provider_override(None)
    monkeypatch.setenv("AI_PROVIDER", "xai")
    monkeypatch.setenv("XAI_API_KEY", "")
    get_settings.cache_clear()
    snapshot = describe_ai_provider(probe=False)
    assert snapshot["provider"] == "xai"
    assert snapshot["configured"] is False
    assert snapshot["status"] == "not_configured"
    get_settings.cache_clear()


def test_xai_probe_reports_model_without_secret() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/models")
        return httpx.Response(200, json={"data": [{"id": "grok-4.7"}]})

    result = _provider(handler).probe()
    assert result["reachable"] is True
    assert "test-key" not in json.dumps(result)


@pytest.mark.skipif(
    os.environ.get("XAI_LIVE_TEST") != "1" or not os.environ.get("XAI_API_KEY"),
    reason="Live xAI checks stay off unless XAI_LIVE_TEST=1 and XAI_API_KEY is set.",
)
def test_live_xai_probe_opt_in() -> None:
    provider = XAIProvider(
        api_key=os.environ["XAI_API_KEY"],
        model=os.environ.get("AI_MODEL") or "grok-4.7",
        base_url=os.environ.get("XAI_BASE_URL") or "https://api.x.ai/v1",
    )
    result = provider.probe()
    assert "api_key" not in result
    assert result["configured"] is True
