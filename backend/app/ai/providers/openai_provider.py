import json
import logging
import time
from typing import Any

import httpx

from app.ai.providers.base import (
    LLMProviderError,
    ProviderUsage,
    StructuredGeneration,
    StructuredGenerationRequest,
)

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504}


class OpenAIProvider:
    name = "openai"

    def __init__(
        self,
        *,
        api_key: str | None,
        model: str,
        base_url: str,
        max_retries: int = 2,
        client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._max_retries = max(0, max_retries)
        self._client = client

    def generate_structured(self, request: StructuredGenerationRequest) -> StructuredGeneration:
        if not self._api_key:
            raise LLMProviderError(
                "PROVIDER_NOT_CONFIGURED",
                "The OpenAI provider is selected but no API key is configured.",
            )

        payload = {
            "model": self._model,
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": request.schema.__name__,
                    "strict": True,
                    "schema": _openai_schema(request.schema.model_json_schema()),
                },
            },
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        last_error: LLMProviderError | None = None
        attempts = self._max_retries + 1
        for attempt in range(1, attempts + 1):
            try:
                response = self._post(payload, headers, request.timeout_seconds)
            except httpx.TimeoutException as exc:
                last_error = LLMProviderError(
                    "PROVIDER_TIMEOUT",
                    "The LLM provider timed out.",
                )
                logger.warning("OpenAI request timed out on attempt %s", attempt)
                if attempt >= attempts:
                    raise last_error from exc
                time.sleep(min(2 ** (attempt - 1), 4))
                continue
            except httpx.HTTPError as exc:
                last_error = LLMProviderError(
                    "PROVIDER_UNAVAILABLE",
                    "The LLM provider could not be reached.",
                )
                logger.warning("OpenAI request failed on attempt %s", attempt)
                if attempt >= attempts:
                    raise last_error from exc
                time.sleep(min(2 ** (attempt - 1), 4))
                continue

            if response.status_code in RETRYABLE_STATUS and attempt < attempts:
                logger.warning(
                    "OpenAI returned retryable status %s on attempt %s",
                    response.status_code,
                    attempt,
                )
                time.sleep(min(2 ** (attempt - 1), 4))
                continue
            if response.status_code >= 400:
                raise LLMProviderError(
                    "PROVIDER_REQUEST_FAILED",
                    "The LLM provider rejected the extraction request.",
                )
            return _parse_openai_response(response.json(), self._model)

        raise last_error or LLMProviderError(
            "PROVIDER_REQUEST_FAILED",
            "The LLM provider could not complete the extraction request.",
        )

    def _post(
        self, payload: dict[str, Any], headers: dict[str, str], timeout_seconds: float
    ) -> httpx.Response:
        url = f"{self._base_url}/chat/completions"
        if self._client is not None:
            return self._client.post(url, json=payload, headers=headers, timeout=timeout_seconds)
        with httpx.Client(timeout=timeout_seconds) as client:
            return client.post(url, json=payload, headers=headers)


def _openai_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Adapt a Pydantic JSON schema for OpenAI strict structured outputs."""
    adapted = json.loads(json.dumps(schema))
    _force_strict(adapted)
    return adapted


def _force_strict(node: Any) -> None:
    if isinstance(node, dict):
        if node.get("type") == "object" or "properties" in node:
            node["additionalProperties"] = False
            properties = node.get("properties") or {}
            node["required"] = list(properties)
        node.pop("default", None)
        for value in node.values():
            _force_strict(value)
    elif isinstance(node, list):
        for item in node:
            _force_strict(item)


def _parse_openai_response(body: dict[str, Any], model: str) -> StructuredGeneration:
    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMProviderError(
            "PROVIDER_INVALID_RESPONSE",
            "The LLM provider returned an unexpected response.",
        ) from exc
    if not isinstance(content, str) or not content.strip():
        raise LLMProviderError(
            "PROVIDER_INVALID_RESPONSE",
            "The LLM provider returned an empty extraction.",
        )
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise LLMProviderError(
            "PROVIDER_INVALID_JSON",
            "The LLM provider did not return valid JSON.",
        ) from exc
    if not isinstance(data, dict):
        raise LLMProviderError(
            "PROVIDER_INVALID_JSON",
            "The LLM provider did not return a JSON object.",
        )
    usage_body = body.get("usage") or {}
    usage = ProviderUsage(
        input_tokens=usage_body.get("prompt_tokens"),
        output_tokens=usage_body.get("completion_tokens"),
        total_tokens=usage_body.get("total_tokens"),
    )
    return StructuredGeneration(
        data=data,
        raw_text=content,
        model_name=body.get("model") or model,
        model_version=body.get("system_fingerprint"),
        usage=usage,
    )
