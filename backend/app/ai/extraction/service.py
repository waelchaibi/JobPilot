import logging

from pydantic import ValidationError

from app.ai.extraction.refine import refine_job_requirements
from app.ai.extraction.schema import (
    ExtractedRequirement,
    JobExtractionResult,
    normalize_extraction_payload,
)
from app.ai.prompts.loader import load_extract_job_prompt, render_extract_job_user_prompt
from app.ai.providers.base import LLMProvider, LLMProviderError, StructuredGenerationRequest
from app.config import get_settings

logger = logging.getLogger(__name__)


def _attach_stated_requirements(result: JobExtractionResult) -> JobExtractionResult:
    """Turn stated experience or education text into matchable requirements."""
    requirements = list(result.requirements)
    categories = {item.category for item in requirements}
    if result.required_experience and "experience" not in categories:
        requirements.append(
            ExtractedRequirement(
                name=result.required_experience[:255],
                normalized_name=" ".join(result.required_experience.lower().split())[:255],
                requirement_type="required",
                category="experience",
                evidence_text=result.required_experience[:2000],
                confidence=0.8,
            )
        )
    if result.education_requirements and "education" not in categories:
        requirements.append(
            ExtractedRequirement(
                name=result.education_requirements[:255],
                normalized_name=" ".join(result.education_requirements.lower().split())[:255],
                requirement_type="required",
                category="education",
                evidence_text=result.education_requirements[:2000],
                confidence=0.8,
            )
        )
    result.requirements = requirements
    return result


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
    except LLMProviderError as exc:
        logger.warning(
            "Job extraction failed provider=%s error_code=%s",
            provider.name,
            exc.code,
        )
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

    result = _attach_stated_requirements(result)
    result = refine_job_requirements(result, description)

    metadata = {
        "provider": provider.name,
        "model_name": generation.model_name,
        "model_version": generation.model_version,
        "usage": generation.usage.as_dict(),
    }
    return result, metadata
