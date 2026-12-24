"""Extract master CV facts and apply them only after candidate verification."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.cv_extraction.complete import (
    canonicalize_education_item,
    canonicalize_experience_item,
    complete_cv_extraction,
    normalize_languages,
)
from app.ai.cv_extraction.schema import (
    CV_SCHEMA_VERSION,
    CvExtractionResult,
    classify_cv_extraction,
    normalize_cv_payload,
)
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
from app.modules.profile.schemas import (
    EducationWrite,
    EvidenceWrite,
    ExperienceWrite,
    PreferencesPatch,
    ProfilePatch,
    ProjectWrite,
    SkillWrite,
)
from app.modules.profile.service import (
    add_evidence,
    add_skill,
    get_or_create_profile,
    patch_profile,
)
from app.modules.search.models import CvExtractionRun
from app.modules.search.schemas import CvFacts, CvVerifyRequest

logger = logging.getLogger(__name__)

REVIEWABLE_STATUSES = {"succeeded", "partial"}
PROVIDER_UNAVAILABLE_CODES = {
    "PROVIDER_NOT_CONFIGURED",
    "PROVIDER_UNAVAILABLE",
    "PROVIDER_TIMEOUT",
    "PROVIDER_AUTH_FAILED",
    "PROVIDER_RATE_LIMITED",
    "PROVIDER_MODEL_UNAVAILABLE",
    "PROVIDER_REQUEST_FAILED",
}
INVALID_RESPONSE_CODES = {
    "PROVIDER_INVALID_RESPONSE",
    "PROVIDER_INVALID_JSON",
    "EXTRACTION_SCHEMA_INVALID",
}


def _now() -> datetime:
    return datetime.now(UTC)


def _status_for_provider_error(code: str) -> str:
    if code in PROVIDER_UNAVAILABLE_CODES:
        return "provider_unavailable"
    if code in INVALID_RESPONSE_CODES:
        return "invalid_response"
    return "failed"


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
    try:
        result = CvExtractionResult.model_validate(normalize_cv_payload(generation.data))
        result = complete_cv_extraction(result, text)
    except ValidationError as exc:
        raise LLMProviderError(
            "EXTRACTION_SCHEMA_INVALID",
            "The CV extraction output did not match the required schema.",
        ) from exc
    metadata = {
        "provider": provider.name,
        "model_name": generation.model_name,
        "model_version": generation.model_version,
    }
    logger.info(
        "CV extraction provider=%s model=%s facts_present=%s",
        provider.name,
        generation.model_name,
        result.has_any_fact(),
    )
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
    except AppError as exc:
        run.status = "failed"
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        run.error_code = str(detail.get("code") or "CV_EXTRACTION_FAILED")
        run.error_summary = str(detail.get("message") or "The CV extraction failed.")
        db.commit()
        db.refresh(run)
        return run
    except LLMProviderError as exc:
        run.status = _status_for_provider_error(exc.code)
        run.error_code = exc.code
        run.error_summary = exc.message
        run.provider = get_settings().resolved_ai_provider()
        db.commit()
        db.refresh(run)
        logger.warning(
            "CV extraction failed provider=%s status=%s error_code=%s",
            run.provider,
            run.status,
            exc.code,
        )
        return run
    status = classify_cv_extraction(result, document.extracted_text)
    run.status = status
    run.provider = metadata["provider"]
    run.model_name = metadata["model_name"]
    run.extracted_facts = result.model_dump()
    if status == "empty":
        run.error_code = "CV_EXTRACTION_EMPTY"
        run.error_summary = "No candidate facts were extracted from the CV."
        logger.info(
            "CV extraction empty provider=%s model=%s document=%s",
            run.provider,
            run.model_name,
            document.id,
        )
    elif status == "partial":
        run.error_code = None
        run.error_summary = "The CV extraction found some facts, but the result is incomplete."
        logger.info(
            "CV extraction partial provider=%s model=%s document=%s",
            run.provider,
            run.model_name,
            document.id,
        )
    else:
        run.error_code = None
        run.error_summary = None
        logger.info(
            "CV extraction succeeded provider=%s model=%s document=%s",
            run.provider,
            run.model_name,
            document.id,
        )
    db.commit()
    db.refresh(run)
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


def _normalized_verify_facts(facts: CvFacts) -> CvFacts:
    payload = facts.model_dump()
    payload["education"] = [
        canonicalize_education_item(item)
        for item in payload.get("education") or []
        if isinstance(item, dict)
    ]
    payload["experience"] = [
        canonicalize_experience_item(item)
        for item in payload.get("experience") or []
        if isinstance(item, dict)
    ]
    payload["languages"] = normalize_languages(payload.get("languages") or [])
    return CvFacts.model_validate(payload)


def _keep_existing(current: str | None, incoming: str | None, overwrite: bool) -> str | None:
    if incoming is None:
        return current
    if current and current.strip() and not overwrite:
        return current
    return incoming


def verify_cv_extraction(db: Session, run_id: UUID, payload: CvVerifyRequest) -> CvExtractionRun:
    run = get_cv_extraction(db, run_id)
    if run.status not in REVIEWABLE_STATUSES:
        raise AppError(
            409,
            "CV_EXTRACTION_NOT_READY",
            "Extract usable CV facts before verifying them.",
        )
    if not payload.confirm:
        raise AppError(
            422,
            "CV_VERIFICATION_REQUIRED",
            "Confirm the extracted facts before they become profile evidence.",
        )
    facts = _normalized_verify_facts(payload.facts)
    profile = get_or_create_profile(db)
    overwrite = bool(payload.overwrite_existing)
    incoming_email = facts.email if facts.email and "@" in facts.email else None
    patch_profile(
        db,
        ProfilePatch(
            full_name=_keep_existing(profile.full_name, facts.full_name, overwrite),
            email=_keep_existing(profile.email, incoming_email, overwrite),
            phone=_keep_existing(profile.phone, facts.phone, overwrite),
            location=_keep_existing(profile.location, facts.location, overwrite),
            professional_summary=_keep_existing(
                profile.professional_summary, facts.professional_summary, overwrite
            ),
        ),
    )
    existing_skills = {skill.normalized_name for skill in profile.skills}
    for skill in facts.combined_skills():
        if skill.strip().lower() not in existing_skills:
            add_skill(db, SkillWrite(name=skill))
            existing_skills.add(skill.strip().lower())
    experience = [
        ExperienceWrite(
            company=item.get("company"),
            job_title=item.get("job_title") or item.get("title"),
            location=item.get("location"),
            start_date=item.get("start_date"),
            end_date=item.get("end_date"),
            description=item.get("description") or item.get("duration"),
        )
        for item in facts.experience
        if isinstance(item, dict)
    ]
    education = [
        EducationWrite(
            institution=item.get("institution"),
            degree=item.get("degree"),
            field_of_study=item.get("field_of_study"),
            start_date=item.get("start_date"),
            end_date=item.get("end_date"),
            description=item.get("description") or item.get("duration"),
        )
        for item in facts.education
        if isinstance(item, dict) and (item.get("institution") or item.get("degree"))
    ]
    projects = [
        ProjectWrite(
            name=item.get("name") or item.get("title"),
            description=item.get("description"),
            technologies=(
                item.get("technologies") if isinstance(item.get("technologies"), list) else []
            ),
            url=item.get("url"),
            outcomes=item.get("outcomes"),
        )
        for item in facts.projects
        if isinstance(item, dict)
    ]
    current = get_or_create_profile(db)
    blank_education = bool(current.education) and all(
        not item.institution and not item.degree for item in current.education
    )
    apply_experience = experience if (overwrite or not current.experience) else None
    apply_education = (
        education if (overwrite or not current.education or blank_education) else None
    )
    apply_projects = projects if (overwrite or not current.projects) else None
    prefs = None
    if facts.languages and (overwrite or not current.preferences.languages):
        prefs = PreferencesPatch(languages=facts.languages)
    if apply_experience or apply_education or apply_projects or prefs:
        patch_profile(
            db,
            ProfilePatch(
                experience=apply_experience,
                education=apply_education,
                projects=apply_projects,
                preferences=prefs,
            ),
        )
    document = get_document(db, run.document_id)
    existing_titles = {item.title.lower() for item in current.evidence}
    for item in facts.experience:
        if not isinstance(item, dict):
            continue
        title = str(item.get("job_title") or item.get("title") or item.get("company") or "").strip()
        if title and title.lower() not in existing_titles:
            add_evidence(
                db,
                EvidenceWrite(
                    evidence_type="employment",
                    title=title[:255],
                    description=item.get("description"),
                    source_document_id=document.id,
                    verified_by_candidate=True,
                ),
            )
            existing_titles.add(title.lower())
    for item in facts.education:
        if not isinstance(item, dict):
            continue
        title = str(
            item.get("degree")
            or item.get("institution")
            or item.get("title")
            or item.get("school")
            or ""
        ).strip()
        if title and title.lower() not in existing_titles:
            add_evidence(
                db,
                EvidenceWrite(
                    evidence_type="education",
                    title=title[:255],
                    description=item.get("description"),
                    source_document_id=document.id,
                    verified_by_candidate=True,
                ),
            )
            existing_titles.add(title.lower())
    for item in facts.projects:
        if not isinstance(item, dict):
            continue
        title = str(item.get("name") or item.get("title") or "").strip()
        if title and title.lower() not in existing_titles:
            add_evidence(
                db,
                EvidenceWrite(
                    evidence_type="project",
                    title=title[:255],
                    description=item.get("description"),
                    source_document_id=document.id,
                    verified_by_candidate=True,
                ),
            )
            existing_titles.add(title.lower())
    for item in facts.certifications:
        if not isinstance(item, dict):
            continue
        title = str(item.get("name") or item.get("title") or "").strip()
        if title and title.lower() not in existing_titles:
            add_evidence(
                db,
                EvidenceWrite(
                    evidence_type="certification",
                    title=title[:255],
                    description=item.get("description") or item.get("issuer"),
                    source_document_id=document.id,
                    verified_by_candidate=True,
                ),
            )
            existing_titles.add(title.lower())
    run.extracted_facts = facts.model_dump()
    run.verified = True
    run.verified_at = _now()
    db.commit()
    db.refresh(run)
    logger.info("Candidate verified CV extraction %s", run.id)
    return run


def reject_cv_extraction(db: Session, run_id: UUID) -> CvExtractionRun:
    run = get_cv_extraction(db, run_id)
    if run.verified:
        raise AppError(
            409,
            "CV_EXTRACTION_ALREADY_VERIFIED",
            "Verified CV facts cannot be rejected.",
        )
    run.status = "failed"
    run.error_code = "CV_EXTRACTION_REJECTED"
    run.error_summary = "The candidate rejected the extracted CV facts."
    run.verified = False
    db.commit()
    db.refresh(run)
    logger.info("Candidate rejected CV extraction %s", run.id)
    return run
