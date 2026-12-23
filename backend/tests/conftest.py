import os

import pytest

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://jobpilot:change-me@localhost:5432/jobpilot",
)
os.environ.setdefault("LLM_PROVIDER", "fixture")
os.environ.setdefault("AI_PROVIDER", "fixture")
os.environ.setdefault("CELERY_TASK_ALWAYS_EAGER", "true")
os.environ.setdefault("CELERY_BROKER_URL", "memory://")
os.environ.setdefault("CELERY_RESULT_BACKEND", "cache+memory://")
os.environ.setdefault("DOCUMENT_STORAGE_DIR", "/tmp/jobpilot-test-documents")


@pytest.fixture(autouse=True)
def _reset_ai_settings() -> None:
    from app.ai.providers.factory import set_llm_provider_override
    from app.config import get_settings

    get_settings.cache_clear()
    set_llm_provider_override(None)
    yield
    set_llm_provider_override(None)
    get_settings.cache_clear()
