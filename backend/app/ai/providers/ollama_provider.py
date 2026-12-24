"""Local Ollama provider with structured JSON output."""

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
DEFAULT_BASE_URL = "http://localhost:11434"


class OllamaProvider:
    name = "ollama"

    def __init__(
        self,
        *,
        model: str,
        base_url: str = DEFAULT_BASE_URL,
        max_retries: int = 2,
        client: httpx.Client | None = None,
    ) -> None:
        self._model = (model or "").strip()
        self._base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self._max_retries = max(0, max_retries)
        self._client = client

    @property
    def model(self) -> str:
        return self._model

    def generate_structured(self, request: StructuredGenerationRequest) -> StructuredGeneration:
        if not self._model:
            raise LLMProviderError(
                "PROVIDER_MODEL_UNAVAILABLE",
                "The Ollama provider is selected but AI_MODEL is not configured.",
            )

        payload = {
            "model": self._model,
            "stream": False,
            "format": ollama_schema(request.schema.model_json_schema()),
            "options": {"temperature": 0},
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
        }

        last_error: LLMProviderError | None = None
        attempts = self._max_retries + 1
        used_json_fallback = False
        for attempt in range(1, attempts + 1):
            try:
                response = self._post("/api/chat", payload, request.timeout_seconds)
            except httpx.TimeoutException as exc:
                last_error = LLMProviderError(
                    "PROVIDER_TIMEOUT",
                    "The Ollama provider timed out.",
                )
                logger.warning(
                    "Ollama request timed out provider=ollama model=%s attempt=%s cause=timeout",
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
                    "The Ollama provider could not be reached.",
                )
                logger.warning(
                    "Ollama request failed provider=ollama model=%s attempt=%s cause=unavailable",
                    self._model,
                    attempt,
                )
                if attempt >= attempts:
                    raise last_error from exc
                time.sleep(min(2 ** (attempt - 1), 4))
                continue

            if response.status_code == 404 or _model_unavailable(response):
                logger.warning(
                    "Ollama model unavailable provider=ollama model=%s status=%s cause=config",
                    self._model,
                    response.status_code,
                )
                raise LLMProviderError(
                    "PROVIDER_MODEL_UNAVAILABLE",
                    f"The configured Ollama model '{self._model}' is unavailable.",
                )
            if (
                not used_json_fallback
                and payload.get("format") != "json"
                and _schema_format_rejected(response)
            ):
                logger.warning(
                    "Ollama rejected schema format provider=ollama model=%s; retrying JSON mode",
                    self._model,
                )
                payload["format"] = "json"
                used_json_fallback = True
                continue
            if response.status_code in RETRYABLE_STATUS and attempt < attempts:
                logger.warning(
                    "Ollama retryable status provider=ollama model=%s status=%s attempt=%s",
                    self._model,
                    response.status_code,
                    attempt,
                )
                time.sleep(min(2 ** (attempt - 1), 4))
                continue
            if response.status_code >= 400:
                logger.warning(
                    "Ollama rejected request provider=ollama model=%s status=%s cause=error",
                    self._model,
                    response.status_code,
                )
                raise LLMProviderError(
                    "PROVIDER_REQUEST_FAILED",
                    "The Ollama provider rejected the extraction request.",
                )
            generation = _parse_ollama_response(response.json(), self._model)
            logger.info(
                "Ollama structured generation succeeded provider=ollama model=%s purpose=%s",
                generation.model_name,
                request.purpose,
            )
            return generation

        raise last_error or LLMProviderError(
            "PROVIDER_REQUEST_FAILED",
            "The Ollama provider could not complete the extraction request.",
        )

    def probe(self, timeout_seconds: float = 8) -> dict[str, Any]:
        """Check reachability and whether the configured model is present."""
        if not self._model:
            return {
                "reachable": False,
                "configured": False,
                "error_kind": "configuration",
                "detail": "AI_MODEL is not configured.",
            }
        try:
            response = self._get("/api/tags", timeout_seconds)
        except httpx.TimeoutException:
            logger.warning(
                "Ollama probe timed out provider=ollama model=%s cause=timeout", self._model
            )
            return {
                "reachable": False,
                "configured": True,
                "error_kind": "timeout",
                "detail": "The Ollama provider timed out.",
            }
        except httpx.HTTPError:
            logger.warning(
                "Ollama probe failed provider=ollama model=%s cause=unavailable", self._model
            )
            return {
                "reachable": False,
                "configured": True,
                "error_kind": "unavailable",
                "detail": "The Ollama provider could not be reached.",
            }
        if response.status_code >= 400:
            logger.warning(
                "Ollama probe rejected provider=ollama model=%s status=%s cause=error",
                self._model,
                response.status_code,
            )
            return {
                "reachable": False,
                "configured": True,
                "error_kind": "error",
                "detail": "The Ollama provider rejected the diagnostic request.",
            }
        models = _model_names(response)
        if not _model_is_present(self._model, models):
            logger.warning(
                "Ollama configured model missing provider=ollama model=%s cause=configuration",
                self._model,
            )
            return {
                "reachable": True,
                "configured": True,
                "error_kind": "configuration",
                "detail": f"The configured Ollama model '{self._model}' is unavailable.",
            }
        logger.info("Ollama probe succeeded provider=ollama model=%s reachable=true", self._model)
        return {
            "reachable": True,
            "configured": True,
            "error_kind": None,
            "detail": None,
        }

    def _post(self, path: str, payload: dict[str, Any], timeout_seconds: float) -> httpx.Response:
        url = f"{self._base_url}{path}"
        if self._client is not None:
            return self._client.post(url, json=payload, timeout=timeout_seconds)
        with httpx.Client(timeout=timeout_seconds) as client:
            return client.post(url, json=payload)

    def _get(self, path: str, timeout_seconds: float) -> httpx.Response:
        url = f"{self._base_url}{path}"
        if self._client is not None:
            return self._client.get(url, timeout=timeout_seconds)
        with httpx.Client(timeout=timeout_seconds) as client:
            return client.get(url)


def ollama_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Adapt a Pydantic JSON schema for Ollama structured outputs."""
    adapted = json.loads(json.dumps(schema))
    _prepare_schema(adapted)
    return adapted


def _prepare_schema(node: Any) -> None:
    if isinstance(node, dict):
        node.pop("default", None)
        for value in node.values():
            _prepare_schema(value)
    elif isinstance(node, list):
        for item in node:
            _prepare_schema(item)


def _error_text(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return (response.text or "").lower()
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, str):
            return error.lower()
        return json.dumps(body).lower()
    return str(body).lower()


def _model_unavailable(response: httpx.Response) -> bool:
    if response.status_code not in {400, 404, 422}:
        return False
    text = _error_text(response)
    return "model" in text and any(
        token in text
        for token in ("not found", "unavailable", "does not exist", "unknown model", "try pulling")
    )


def _schema_format_rejected(response: httpx.Response) -> bool:
    if response.status_code not in {400, 422}:
        return False
    text = _error_text(response)
    return any(token in text for token in ("format", "schema", "json schema"))


def _model_names(response: httpx.Response) -> set[str]:
    try:
        body = response.json()
    except ValueError:
        return set()
    items = body.get("models") if isinstance(body, dict) else None
    if not isinstance(items, list):
        return set()
    names: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        for key in ("name", "model"):
            value = item.get(key)
            if value:
                names.add(str(value))
    return names


def _model_is_present(configured: str, installed: set[str]) -> bool:
    if not installed:
        return False
    wanted = configured.strip()
    if wanted in installed:
        return True
    wanted_base = wanted.split(":", 1)[0]
    for name in installed:
        if name == wanted or name.startswith(f"{wanted}:"):
            return True
        if ":" not in wanted and name.split(":", 1)[0] == wanted_base:
            return True
    return False


def _strip_json_content(content: str) -> str:
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines:
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    return text


def _parse_ollama_response(body: dict[str, Any], model: str) -> StructuredGeneration:
    try:
        message = body["message"]
        content = message["content"] if isinstance(message, dict) else None
    except (KeyError, TypeError) as exc:
        raise LLMProviderError(
            "PROVIDER_INVALID_RESPONSE",
            "The Ollama provider returned an unexpected response.",
        ) from exc
    if not isinstance(content, str) or not content.strip():
        raise LLMProviderError(
            "PROVIDER_INVALID_RESPONSE",
            "The Ollama provider returned an empty extraction.",
        )
    cleaned = _strip_json_content(content)
    if not cleaned:
        raise LLMProviderError(
            "PROVIDER_INVALID_RESPONSE",
            "The Ollama provider returned an empty extraction.",
        )
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMProviderError(
            "PROVIDER_INVALID_JSON",
            "The Ollama provider did not return valid JSON.",
        ) from exc
    if not isinstance(data, dict):
        raise LLMProviderError(
            "PROVIDER_INVALID_JSON",
            "The Ollama provider did not return a JSON object.",
        )
    prompt_tokens = body.get("prompt_eval_count")
    completion_tokens = body.get("eval_count")
    total_tokens = None
    if isinstance(prompt_tokens, int) or isinstance(completion_tokens, int):
        total_tokens = (prompt_tokens or 0) + (completion_tokens or 0)
    usage = ProviderUsage(
        input_tokens=prompt_tokens if isinstance(prompt_tokens, int) else None,
        output_tokens=completion_tokens if isinstance(completion_tokens, int) else None,
        total_tokens=total_tokens,
    )
    return StructuredGeneration(
        data=data,
        raw_text=cleaned,
        model_name=body.get("model") or model,
        model_version=None,
        usage=usage,
    )
