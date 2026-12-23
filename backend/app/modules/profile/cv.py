"""Extract master CV facts and apply them only after candidate verification."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.cv_extraction.schema import CV_SCHEMA_VERSION, CvExtractionResult
from app.ai.prompts.loader import (
    EXTRACT_CV_PROMPT_VERSION,
    load_extract_cv_prompt,
    render_extract_cv_user_prompt,
)
from app.ai.providers.base import LLMProviderError, StructuredGenerationRequest
from app.ai.providers.factory import get_llm_provider
from app.config import get_settings
from app.core.errors import AppError
from app.modules.documents.models import Document
from app.modules.documents.service import get_document
from app.modules.profile.schemas import EducationWrite, ExperienceWrite, ProfilePatch, SkillWrite
from app.modules.profile.service import add_skill, get_or_create_profile, patch_profile
from app.modules.search.models import CvExtractionRun
from app.modules.search.schemas import CvFacts, CvVerifyRequest

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(UTC)


def extract_cv_facts(document: Document) -> tuple[CvExtractionResult, dict]:
    text = (document.extracted_text or "").strip()
    if not text:
        raise AppError(
            422,
            "CV_TEXT_REQUIRED",
            "The uploaded CV did not contain readable text to extract.",
        )
    settings = get_settings()
    provider = get_llm_provider()
    request = StructuredGenerationRequest(
        system_prompt=load_extract_cv_prompt(),
        user_prompt=render_extract_cv_user_prompt(text),
        schema=CvExtractionResult,
        timeout_seconds=settings.llm_timeout_seconds,
        untrusted_text=text,
        purpose="extract_cv_facts",
        context={"document_id": str(document.id)},
    )
    try:
        generation = provider.generate_structured(request)
    except LLMProviderError:
        raise
    result = CvExtractionResult.model_validate(generation.data)
    metadata = {
        "provider": provider.name,
        "model_name": generation.model_name,
        "model_version": generation.model_version,
    }
    return result, metadata


def queue_cv_extraction(db: Session, document_id: UUID) -> CvExtractionRun:
    document = get_document(db, document_id)
    if document.document_type != "base_cv":
        raise AppError(
            422, "VALIDATION_ERROR", "Only a master CV can be extracted for the profile."
        )
    run = CvExtractionRun(
        document_id=document.id,
        status="running",
        prompt_version=EXTRACT_CV_PROMPT_VERSION,
        schema_version=CV_SCHEMA_VERSION,
        verified=False,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    try:
        result, metadata = extract_cv_facts(document)
    except (AppError, LLMProviderError) as exc:
        run.status = "failed"
        run.error_code = getattr(exc, "code", "CV_EXTRACTION_FAILED")
        run.error_summary = getattr(exc, "message", "The CV extraction failed.")
        db.commit()
        db.refresh(run)
        return run
    run.status = "succeeded"
    run.provider = metadata["provider"]
    run.model_name = metadata["model_name"]
    run.extracted_facts = result.model_dump()
    run.error_code = None
    run.error_summary = None
    db.commit()
    db.refresh(run)
    logger.info("Extracted unverified CV facts for document %s", document.id)
    return run


def get_cv_extraction(db: Session, run_id: UUID) -> CvExtractionRun:
    run = db.get(CvExtractionRun, run_id)
    if run is None:
        raise AppError(
            404, "CV_EXTRACTION_NOT_FOUND", "The requested CV extraction does not exist."
        )
    return run


def latest_cv_extraction(db: Session, document_id: UUID) -> CvExtractionRun | None:
    get_document(db, document_id)
    return db.scalar(
        select(CvExtractionRun)
        .where(CvExtractionRun.document_id == document_id)
        .order_by(CvExtractionRun.created_at.desc())
    )


def verify_cv_extraction(db: Session, run_id: UUID, payload: CvVerifyRequest) -> CvExtractionRun:
    run = get_cv_extraction(db, run_id)
    if run.status != "succeeded":
        raise AppError(409, "CV_EXTRACTION_NOT_READY", "Extract the CV before verifying facts.")
    if not payload.confirm:
        raise AppError(
            422,
            "CV_VERIFICATION_REQUIRED",
            "Confirm the extracted facts before they become profile evidence.",
        )
    facts: CvFacts = payload.facts
    profile = get_or_create_profile(db)
    patch_profile(
        db,
        ProfilePatch(
            full_name=facts.full_name,
            location=facts.location,
            professional_summary=facts.professional_summary,
        ),
    )
    existing_skills = {skill.normalized_name for skill in profile.skills}
    for skill in facts.skills:
        if skill.strip().lower() not in existing_skills:
            add_skill(db, SkillWrite(name=skill))
    experience = [
        ExperienceWrite(
            company=item.get("company"),
            job_title=item.get("job_title") or item.get("title"),
            location=item.get("location"),
            description=item.get("description"),
        )
        for item in facts.experience
        if isinstance(item, dict)
    ]
    education = [
        EducationWrite(
            institution=item.get("institution"),
            degree=item.get("degree"),
            field_of_study=item.get("field_of_study"),
            description=item.get("description"),
        )
        for item in facts.education
        if isinstance(item, dict)
    ]
    if experience or education or facts.languages:
        current = get_or_create_profile(db)
        prefs = None
        if facts.languages:
            from app.modules.profile.schemas import PreferencesPatch

            prefs = PreferencesPatch(languages=facts.languages)
        patch_profile(
            db,
            ProfilePatch(
                experience=experience or None,
                education=education or None,
                preferences=prefs,
            ),
        )
        _ = current
    run.extracted_facts = facts.model_dump()
    run.verified = True
    run.verified_at = _now()
    db.commit()
    db.refresh(run)
    logger.info("Candidate verified CV extraction %s", run.id)
    return run
