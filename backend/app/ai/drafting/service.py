import logging

from pydantic import ValidationError

from app.ai.drafting.schema import ApplicationDraftResult
from app.ai.prompts.loader import (
    load_draft_application_prompt,
    render_draft_application_user_prompt,
)
from app.ai.providers.base import LLMProvider, LLMProviderError, StructuredGenerationRequest
from app.config import get_settings

logger = logging.getLogger(__name__)


def draft_application_materials(
    provider: LLMProvider,
    *,
    job_description: str,
    evidence_block: str,
    context: dict,
    uploaded_document_text: str | None = None,
    attempt_number: int = 1,
) -> tuple[ApplicationDraftResult, dict]:
    settings = get_settings()
    request = StructuredGenerationRequest(
        system_prompt=load_draft_application_prompt(),
        user_prompt=render_draft_application_user_prompt(
            job_description=job_description,
            evidence_block=evidence_block,
            uploaded_document_text=uploaded_document_text,
        ),
        schema=ApplicationDraftResult,
        timeout_seconds=settings.llm_timeout_seconds,
        untrusted_text=job_description,
        attempt_number=attempt_number,
        purpose="draft_application",
        context=context,
    )
    try:
        generation = provider.generate_structured(request)
    except LLMProviderError:
        raise
    except Exception as exc:
        logger.warning("LLM provider raised an unexpected error during draft generation")
        raise LLMProviderError(
            "PROVIDER_REQUEST_FAILED",
            "The LLM provider could not complete the draft request.",
        ) from exc

    try:
        result = ApplicationDraftResult.model_validate(generation.data)
    except ValidationError as exc:
        raise LLMProviderError(
            "DRAFT_SCHEMA_INVALID",
            "The draft output did not match the required schema.",
        ) from exc

    metadata = {
        "provider": provider.name,
        "model_name": generation.model_name,
        "model_version": generation.model_version,
        "usage": generation.usage.as_dict(),
    }
    return result, metadata
