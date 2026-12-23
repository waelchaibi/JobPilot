import logging

from pydantic import ValidationError

from app.ai.extraction.schema import JobExtractionResult, normalize_extraction_payload
from app.ai.prompts.loader import load_extract_job_prompt, render_extract_job_user_prompt
from app.ai.providers.base import LLMProvider, LLMProviderError, StructuredGenerationRequest
from app.config import get_settings

logger = logging.getLogger(__name__)


def extract_job_requirements(
    provider: LLMProvider,
    description: str,
    *,
    attempt_number: int = 1,
) -> tuple[JobExtractionResult, dict]:
    settings = get_settings()
    request = StructuredGenerationRequest(
        system_prompt=load_extract_job_prompt(),
        user_prompt=render_extract_job_user_prompt(description),
        schema=JobExtractionResult,
        timeout_seconds=settings.llm_timeout_seconds,
        untrusted_text=description,
        attempt_number=attempt_number,
    )
    try:
        generation = provider.generate_structured(request)
    except LLMProviderError:
        raise
    except Exception as exc:
        logger.warning("LLM provider raised an unexpected error during extraction")
        raise LLMProviderError(
            "PROVIDER_REQUEST_FAILED",
            "The LLM provider could not complete the extraction request.",
        ) from exc

    try:
        result = JobExtractionResult.model_validate(normalize_extraction_payload(generation.data))
    except ValidationError as exc:
        raise LLMProviderError(
            "EXTRACTION_SCHEMA_INVALID",
            "The extraction output did not match the required schema.",
        ) from exc

    metadata = {
        "provider": provider.name,
        "model_name": generation.model_name,
        "model_version": generation.model_version,
        "usage": generation.usage.as_dict(),
    }
    return result, metadata
