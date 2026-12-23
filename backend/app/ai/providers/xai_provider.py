"""Official xAI chat-completions provider with structured JSON output."""

from __future__ import annotations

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
AUTH_STATUS = {401, 403}
DEFAULT_BASE_URL = "https://api.x.ai/v1"


class XAIProvider:
    name = "xai"

    def __init__(
        self,
        *,
        api_key: str | None,
        model: str,
        base_url: str = DEFAULT_BASE_URL,
        max_retries: int = 2,
        client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key.strip() if isinstance(api_key, str) else api_key
        self._model = model
        self._base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self._max_retries = max(0, max_retries)
        self._client = client

    @property
    def model(self) -> str:
        return self._model

    def generate_structured(self, request: StructuredGenerationRequest) -> StructuredGeneration:
        if not self._api_key:
            raise LLMProviderError(
                "PROVIDER_NOT_CONFIGURED",
                "The xAI provider is selected but XAI_API_KEY is not configured.",
            )
        if not self._model:
            raise LLMProviderError(
                "PROVIDER_MODEL_UNAVAILABLE",
                "The xAI provider is selected but AI_MODEL is not configured.",
            )

        payload = {
            "model": self._model,
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": request.schema.__name__,
                    "strict": True,
                    "schema": xai_schema(request.schema.model_json_schema()),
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
                response = self._post(
                    "/chat/completions", payload, headers, request.timeout_seconds
                )
            except httpx.TimeoutException as exc:
                last_error = LLMProviderError(
                    "PROVIDER_TIMEOUT",
                    "The xAI provider timed out.",
                )
                logger.warning(
                    "xAI request timed out provider=xai model=%s attempt=%s cause=timeout",
                    self._model,
                    attempt,
                )
                if attempt >= attempts:
                    raise last_error from exc
                time.sleep(min(2 ** (attempt - 1), 4))
                continue
            except httpx.HTTPError as exc:
                last_error = LLMProviderError(
                    "PROVIDER_UNAVAILABLE",
                    "The xAI provider could not be reached.",
                )
                logger.warning(
                    "xAI request failed provider=xai model=%s attempt=%s cause=unavailable",
                    self._model,
                    attempt,
                )
                if attempt >= attempts:
                    raise last_error from exc
                time.sleep(min(2 ** (attempt - 1), 4))
                continue

            if response.status_code in AUTH_STATUS:
                logger.warning(
                    "xAI authentication failed provider=xai model=%s status=%s cause=configuration",
                    self._model,
                    response.status_code,
                )
                raise LLMProviderError(
                    "PROVIDER_AUTH_FAILED",
                    "The xAI provider rejected the configured API key.",
                )
            if response.status_code == 404 or _model_unavailable(response):
                logger.warning(
                    "xAI model unavailable provider=xai model=%s status=%s cause=configuration",
                    self._model,
                    response.status_code,
                )
                raise LLMProviderError(
                    "PROVIDER_MODEL_UNAVAILABLE",
                    f"The configured xAI model '{self._model}' is unavailable.",
                )
            if response.status_code == 429:
                last_error = LLMProviderError(
                    "PROVIDER_RATE_LIMITED",
                    "The xAI provider rate-limited the request.",
                )
                logger.warning(
                    "xAI rate limited provider=xai model=%s attempt=%s cause=rate_limit",
                    self._model,
                    attempt,
                )
                if attempt >= attempts:
                    raise last_error
                time.sleep(_retry_delay(response, attempt))
                continue
            if response.status_code in RETRYABLE_STATUS and attempt < attempts:
                logger.warning(
                    "xAI returned retryable status provider=xai model=%s status=%s attempt=%s",
                    self._model,
                    response.status_code,
                    attempt,
                )
                time.sleep(min(2 ** (attempt - 1), 4))
                continue
            if response.status_code >= 400:
                logger.warning(
                    "xAI rejected request provider=xai model=%s status=%s cause=error",
                    self._model,
                    response.status_code,
                )
                raise LLMProviderError(
                    "PROVIDER_REQUEST_FAILED",
                    "The xAI provider rejected the extraction request.",
                )
            generation = _parse_xai_response(response.json(), self._model)
            logger.info(
                "xAI structured generation succeeded provider=xai model=%s purpose=%s",
                generation.model_name,
                request.purpose,
            )
            return generation

        raise last_error or LLMProviderError(
            "PROVIDER_REQUEST_FAILED",
            "The xAI provider could not complete the extraction request.",
        )

    def probe(self, timeout_seconds: float = 8) -> dict[str, Any]:
        """Check configuration and reachability without sending CV or job text."""
        if not self._api_key:
            return {
                "reachable": False,
                "configured": False,
                "error_kind": "configuration",
                "detail": "XAI_API_KEY is not configured.",
            }
        if not self._model:
            return {
                "reachable": False,
                "configured": False,
                "error_kind": "configuration",
                "detail": "AI_MODEL is not configured.",
            }
        headers = {"Authorization": f"Bearer {self._api_key}"}
        try:
            response = self._get("/models", headers, timeout_seconds)
        except httpx.TimeoutException:
            logger.warning("xAI probe timed out provider=xai model=%s cause=timeout", self._model)
            return {
                "reachable": False,
                "configured": True,
                "error_kind": "timeout",
                "detail": "The xAI provider timed out.",
            }
        except httpx.HTTPError:
            logger.warning(
                "xAI probe failed provider=xai model=%s cause=unavailable", self._model
            )
            return {
                "reachable": False,
                "configured": True,
                "error_kind": "unavailable",
                "detail": "The xAI provider could not be reached.",
            }
        if response.status_code in AUTH_STATUS:
            logger.warning(
                "xAI probe auth failed provider=xai model=%s cause=configuration",
                self._model,
            )
            return {
                "reachable": False,
                "configured": True,
                "error_kind": "configuration",
                "detail": "The xAI provider rejected the configured API key.",
            }
        if response.status_code == 429:
            logger.warning(
                "xAI probe rate limited provider=xai model=%s cause=rate_limit",
                self._model,
            )
            return {
                "reachable": True,
                "configured": True,
                "error_kind": "rate_limit",
                "detail": "The xAI provider rate-limited the diagnostic request.",
            }
        if response.status_code >= 400:
            logger.warning(
                "xAI probe rejected provider=xai model=%s status=%s cause=error",
                self._model,
                response.status_code,
            )
            return {
                "reachable": False,
                "configured": True,
                "error_kind": "error",
                "detail": "The xAI provider rejected the diagnostic request.",
            }
        models = _model_ids(response)
        if models and self._model not in models and not any(
            item.startswith(self._model) for item in models
        ):
            logger.warning(
                "xAI configured model missing provider=xai model=%s cause=configuration",
                self._model,
            )
            return {
                "reachable": True,
                "configured": True,
                "error_kind": "configuration",
                "detail": f"The configured xAI model '{self._model}' is unavailable.",
            }
        logger.info("xAI probe succeeded provider=xai model=%s reachable=true", self._model)
        return {
            "reachable": True,
            "configured": True,
            "error_kind": None,
            "detail": None,
        }

    def _post(
        self,
        path: str,
        payload: dict[str, Any],
        headers: dict[str, str],
        timeout_seconds: float,
    ) -> httpx.Response:
        url = f"{self._base_url}{path}"
        if self._client is not None:
            return self._client.post(url, json=payload, headers=headers, timeout=timeout_seconds)
        with httpx.Client(timeout=timeout_seconds) as client:
            return client.post(url, json=payload, headers=headers)

    def _get(self, path: str, headers: dict[str, str], timeout_seconds: float) -> httpx.Response:
        url = f"{self._base_url}{path}"
        if self._client is not None:
            return self._client.get(url, headers=headers, timeout=timeout_seconds)
        with httpx.Client(timeout=timeout_seconds) as client:
            return client.get(url, headers=headers)


def xai_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Adapt a Pydantic JSON schema for xAI structured outputs."""
    adapted = json.loads(json.dumps(schema))
    _prepare_schema(adapted)
    return adapted


def _prepare_schema(node: Any) -> None:
    if isinstance(node, dict):
        node.pop("default", None)
        # xAI defaults additionalProperties to false. Nested additionalProperties:false
        # has been rejected by some xAI schema validators, so strip it and keep types.
        node.pop("additionalProperties", None)
        properties = node.get("properties")
        if isinstance(properties, dict):
            node["required"] = list(properties)
        for value in node.values():
            _prepare_schema(value)
    elif isinstance(node, list):
        for item in node:
            _prepare_schema(item)


def _retry_delay(response: httpx.Response, attempt: int) -> float:
    retry_after = response.headers.get("Retry-After")
    if retry_after:
        try:
            return min(max(float(retry_after), 0.0), 8.0)
        except ValueError:
            pass
    return min(2 ** (attempt - 1), 4)


def _model_unavailable(response: httpx.Response) -> bool:
    if response.status_code not in {400, 404, 422}:
        return False
    try:
        body = response.json()
    except ValueError:
        return False
    text = json.dumps(body).lower()
    return "model" in text and any(
        token in text for token in ("not found", "unavailable", "does not exist", "unknown model")
    )


def _model_ids(response: httpx.Response) -> set[str]:
    try:
        body = response.json()
    except ValueError:
        return set()
    items = body.get("data") if isinstance(body, dict) else None
    if not isinstance(items, list):
        return set()
    ids: set[str] = set()
    for item in items:
        if isinstance(item, dict) and item.get("id"):
            ids.add(str(item["id"]))
    return ids


def _content_text(content: Any) -> str | None:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        joined = "".join(parts).strip()
        return joined or None
    return None


def _parse_xai_response(body: dict[str, Any], model: str) -> StructuredGeneration:
    try:
        content = _content_text(body["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMProviderError(
            "PROVIDER_INVALID_RESPONSE",
            "The xAI provider returned an unexpected response.",
        ) from exc
    if not content:
        raise LLMProviderError(
            "PROVIDER_INVALID_RESPONSE",
            "The xAI provider returned an empty extraction.",
        )
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise LLMProviderError(
            "PROVIDER_INVALID_JSON",
            "The xAI provider did not return valid JSON.",
        ) from exc
    if not isinstance(data, dict):
        raise LLMProviderError(
            "PROVIDER_INVALID_JSON",
            "The xAI provider did not return a JSON object.",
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
