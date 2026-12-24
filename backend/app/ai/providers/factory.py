import logging

from app.ai.providers.base import LLMProvider, LLMProviderError
from app.ai.providers.fixture_provider import FixtureProvider
from app.ai.providers.ollama_provider import OllamaProvider
from app.ai.providers.openai_provider import OpenAIProvider
from app.ai.providers.xai_provider import XAIProvider
from app.config import get_settings

logger = logging.getLogger(__name__)

_override: LLMProvider | None = None


def set_llm_provider_override(provider: LLMProvider | None) -> None:
    global _override
    _override = provider


def get_llm_provider() -> LLMProvider:
    if _override is not None:
        return _override
    settings = get_settings()
    provider_name = settings.resolved_ai_provider()
    model = settings.resolved_ai_model(provider_name)
    if provider_name == "xai":
        logger.info("Active AI provider=xai model=%s", model)
        return XAIProvider(
            api_key=settings.xai_api_key,
            model=model,
            base_url=settings.xai_base_url,
            max_retries=settings.llm_max_retries,
        )
    if provider_name == "openai":
        logger.info("Active AI provider=openai model=%s", model)
        return OpenAIProvider(
            api_key=settings.openai_api_key,
            model=model,
            base_url=settings.openai_base_url,
            max_retries=settings.llm_max_retries,
        )
    if provider_name == "ollama":
        logger.info("Active AI provider=ollama model=%s", model or "(unset)")
        return OllamaProvider(
            model=model,
            base_url=settings.ollama_base_url,
            max_retries=settings.llm_max_retries,
        )
    if provider_name == "fixture":
        logger.info("Active AI provider=fixture model=fixture")
        return FixtureProvider()
    raise LLMProviderError(
        "PROVIDER_NOT_CONFIGURED",
        f"Unknown AI provider '{provider_name}'. Use fixture, openai, xai, or ollama.",
    )


def describe_ai_provider(*, probe: bool = True) -> dict[str, object]:
    """Return a secret-free diagnostic snapshot of the active provider."""
    settings = get_settings()
    provider_name = settings.resolved_ai_provider()
    model = settings.resolved_ai_model(provider_name)
    snapshot: dict[str, object] = {
        "provider": provider_name,
        "model": model,
        "configured": True,
        "reachable": False,
        "status": "unknown",
        "error_kind": None,
        "detail": None,
    }
    try:
        provider = get_llm_provider()
    except LLMProviderError as exc:
        snapshot.update(
            {
                "configured": False,
                "reachable": False,
                "status": "configuration_error",
                "error_kind": "configuration",
                "detail": exc.message,
            }
        )
        logger.warning(
            "AI diagnostic configuration error provider=%s model=%s cause=configuration",
            provider_name,
            model,
        )
        return snapshot

    snapshot["provider"] = provider.name
    if provider.name == "fixture":
        snapshot.update(
            {
                "configured": True,
                "reachable": True,
                "status": "ready",
                "error_kind": None,
                "detail": "Deterministic fixture provider. No live API call is made.",
            }
        )
        logger.info("AI diagnostic provider=fixture model=fixture reachable=true")
        return snapshot

    if provider.name == "xai" and isinstance(provider, XAIProvider):
        if not probe:
            configured = bool(settings.xai_api_key)
            snapshot.update(
                {
                    "configured": configured,
                    "reachable": False,
                    "status": "configured" if configured else "not_configured",
                    "error_kind": None if configured else "configuration",
                    "detail": None if configured else "XAI_API_KEY is not configured.",
                }
            )
            return snapshot
        result = provider.probe()
        snapshot.update(result)
        if result.get("error_kind") == "configuration" and "unavailable" in str(
            result.get("detail") or ""
        ):
            snapshot["status"] = "model_unavailable"
        elif not result.get("configured"):
            snapshot["status"] = "not_configured"
        elif result.get("reachable"):
            snapshot["status"] = "ready"
        else:
            snapshot["status"] = "unreachable"
        logger.info(
            "AI diagnostic provider=xai model=%s reachable=%s error_kind=%s",
            model,
            snapshot["reachable"],
            snapshot["error_kind"],
        )
        return snapshot

    if provider.name == "ollama" and isinstance(provider, OllamaProvider):
        if not probe:
            configured = bool(model)
            snapshot.update(
                {
                    "configured": configured,
                    "reachable": False,
                    "status": "configured" if configured else "not_configured",
                    "error_kind": None if configured else "configuration",
                    "detail": None if configured else "AI_MODEL is not configured.",
                }
            )
            return snapshot
        result = provider.probe()
        snapshot.update(result)
        if result.get("error_kind") == "configuration" and "unavailable" in str(
            result.get("detail") or ""
        ):
            snapshot["status"] = "model_unavailable"
        elif not result.get("configured"):
            snapshot["status"] = "not_configured"
        elif result.get("reachable") and not result.get("error_kind"):
            snapshot["status"] = "ready"
        elif result.get("error_kind") == "timeout":
            snapshot["status"] = "unreachable"
        else:
            snapshot["status"] = "unreachable" if not result.get("reachable") else "error"
        logger.info(
            "AI diagnostic provider=ollama model=%s reachable=%s error_kind=%s",
            model,
            snapshot["reachable"],
            snapshot["error_kind"],
        )
        return snapshot

    configured = bool(settings.openai_api_key) if provider.name == "openai" else True
    snapshot.update(
        {
            "configured": configured,
            "reachable": configured,
            "status": "ready" if configured else "not_configured",
            "error_kind": None if configured else "configuration",
            "detail": None
            if configured
            else "The OpenAI provider is selected but no API key is configured.",
        }
    )
    return snapshot
