import logging

from pydantic import ValidationError

from app.ai.interview.schema import InterviewPrepResult
from app.ai.prompts.loader import (
    load_prepare_interview_prompt,
    render_prepare_interview_user_prompt,
)
from app.ai.providers.base import LLMProvider, LLMProviderError, StructuredGenerationRequest
from app.config import get_settings

logger = logging.getLogger(__name__)


def prepare_interview_pack(
    provider: LLMProvider,
    *,
    job_description: str,
    evidence_block: str,
    context: dict,
    document_text: str | None = None,
    attempt_number: int = 1,
) -> tuple[InterviewPrepResult, dict]:
    settings = get_settings()
    request = StructuredGenerationRequest(
        system_prompt=load_prepare_interview_prompt(),
        user_prompt=render_prepare_interview_user_prompt(
            job_description=job_description,
            evidence_block=evidence_block,
            document_text=document_text,
        ),
        schema=InterviewPrepResult,
        timeout_seconds=settings.llm_timeout_seconds,
        untrusted_text=job_description,
        attempt_number=attempt_number,
        purpose="prepare_interview",
        context=context,
    )
    try:
        generation = provider.generate_structured(request)
    except LLMProviderError:
        raise
    except Exception as exc:
        logger.warning("LLM provider raised an unexpected error during interview preparation")
        raise LLMProviderError(
            "PROVIDER_REQUEST_FAILED",
            "The LLM provider could not complete the interview preparation request.",
        ) from exc

    try:
        result = InterviewPrepResult.model_validate(generation.data)
    except ValidationError as exc:
        raise LLMProviderError(
            "INTERVIEW_PREP_SCHEMA_INVALID",
            "The interview preparation output did not match the required schema.",
        ) from exc

    result.knows_interviewer_questions = False
    if not result.disclaimer:
        result.disclaimer = (
            "These prompts are preparation material. "
            "They are not the interviewer's actual questions."
        )
    metadata = {
        "provider": provider.name,
        "model_name": generation.model_name,
        "model_version": generation.model_version,
        "usage": generation.usage.as_dict(),
    }
    return result, metadata
