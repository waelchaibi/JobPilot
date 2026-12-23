from app.ai.providers.base import LLMProvider
from app.ai.providers.fixture_provider import FixtureProvider
from app.ai.providers.openai_provider import OpenAIProvider
from app.config import get_settings

_override: LLMProvider | None = None


def set_llm_provider_override(provider: LLMProvider | None) -> None:
    global _override
    _override = provider


def get_llm_provider() -> LLMProvider:
    if _override is not None:
        return _override
    settings = get_settings()
    provider_name = settings.llm_provider.strip().lower()
    if provider_name == "openai":
        return OpenAIProvider(
            api_key=settings.openai_api_key,
            model=settings.openai_model,
            base_url=settings.openai_base_url,
            max_retries=settings.llm_max_retries,
        )
    return FixtureProvider()
