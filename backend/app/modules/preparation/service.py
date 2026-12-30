from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.ai.preparation.schema import PREPARATION_SCHEMA_VERSION
from app.ai.providers.base import LLMProviderError
from app.ai.providers.factory import get_llm_provider
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.modules.applications.models import Application
from app.modules.documents.models import Document
from app.modules.documents.storage import read_bytes
from app.modules.jobs.analysis import (
    execute_extraction_run,
    get_current_requirements,
    queue_job_analysis,
)
from app.modules.jobs.models import Job
from app.modules.jobs.service import get_job
from app.modules.preparation.analysis import analyze_job_for_preparation
from app.modules.preparation.cv import tailor_cv
from app.modules.preparation.facts import collect_verified_evidence, file_sha256, profile_facts_hash
from app.modules.preparation.letter import draft_cover_letter
from app.modules.preparation.lifecycle import (
    FORBIDDEN_STATUSES,
    PREPARATION_STATUSES,
    allowed_next_statuses,
    can_transition,
)
from app.modules.preparation.models import (
    ApplicationPreparation,
    ApplicationPreparationAnswer,
    ApplicationPreparationRun,
    ApplicationPreparationVersion,
)
from app.modules.preparation.questions import build_questions
from app.modules.preparation.versions import (
    get_version,
    latest_master_cv,
    persist_pdf_document,
)
from app.modules.profile.service import get_or_create_profile

__all__ = ["get_version"]

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = {"queued", "running"}
TERMINAL_STATUSES = {"succeeded", "failed"}
PROMPT_NAME = "tailor_cv+draft_cover_letter"
PROMPT_VERSION = "v1"
DISCLAIMER = (
    "JobPilot prepares drafts for candidate review. "
    "It does not submit applications or send messages."
)


def _now() -> datetime:
    return datetime.now(UTC)


def _preparation_query():
    return select(ApplicationPreparation).options(
        selectinload(ApplicationPreparation.versions),
        selectinload(ApplicationPreparation.answers),
    )


def get_preparation(db: Session, preparation_id: UUID) -> ApplicationPreparation:
    profile = get_or_create_profile(db)
    preparation = db.scalar(
        _preparation_query().where(
            ApplicationPreparation.id == preparation_id,
            ApplicationPreparation.candidate_id == profile.id,
        )
    )
    if preparation is None:
        raise AppError(
            404, "PREPARATION_NOT_FOUND", "The requested preparation does not exist."
        )
    return preparation


def get_or_create_preparation(db: Session, job_id: UUID) -> ApplicationPreparation:
    job = get_job(db, job_id)
    profile = get_or_create_profile(db)
    existing = db.scalar(
        _preparation_query().where(
            ApplicationPreparation.candidate_id == profile.id,
            ApplicationPreparation.job_id == job.id,
        )
    )
    if existing is not None:
        application_id = db.scalar(
            select(Application.id).where(
                Application.candidate_id == profile.id, Application.job_id == job.id
            )
        )
        if application_id and existing.application_id is None:
            existing.application_id = application_id
            db.commit()
            db.refresh(existing)
        return existing
    application_id = db.scalar(
        select(Application.id).where(
            Application.candidate_id == profile.id, Application.job_id == job.id
        )
    )
    preparation = ApplicationPreparation(
        candidate_id=profile.id,
        job_id=job.id,
        application_id=application_id,
        status="not_started",
        current_version=0,
        submitted_externally=False,
    )
    db.add(preparation)
    db.commit()
    db.refresh(preparation)
    return get_preparation(db, preparation.id)


def list_preparations(
    db: Session,
    *,
    skip: int,
    limit: int,
    job_id: UUID | None = None,
    status: str | None = None,
) -> tuple[list[tuple[ApplicationPreparation, Job | None]], int]:
    if status is not None and status not in PREPARATION_STATUSES:
        raise AppError(422, "VALIDATION_ERROR", "Unknown preparation status filter.")
    if status in FORBIDDEN_STATUSES:
        raise AppError(422, "VALIDATION_ERROR", "Unknown preparation status filter.")
    profile = get_or_create_profile(db)
    filters = [ApplicationPreparation.candidate_id == profile.id]
    if job_id is not None:
        filters.append(ApplicationPreparation.job_id == job_id)
    if status is not None:
        filters.append(ApplicationPreparation.status == status)
    total = db.scalar(select(func.count()).select_from(ApplicationPreparation).where(*filters))
    items = list(
        db.scalars(
            select(ApplicationPreparation)
            .where(*filters)
            .order_by(ApplicationPreparation.updated_at.desc(), ApplicationPreparation.id.desc())
            .offset(skip)
            .limit(limit)
        )
    )
    jobs = {
        job.id: job
        for job in db.scalars(select(Job).where(Job.id.in_([item.job_id for item in items]))).all()
    } if items else {}
    return [(item, jobs.get(item.job_id)) for item in items], int(total or 0)


def _current_version_row(
    db: Session, preparation: ApplicationPreparation
) -> ApplicationPreparationVersion | None:
    if preparation.current_version <= 0:
        return None
    return get_version(db, preparation.id, preparation.current_version)


def _document_summary(db: Session, document_id: UUID | None) -> dict | None:
    if document_id is None:
        return None
    document = db.scalar(
        select(Document).options(selectinload(Document.claims)).where(Document.id == document_id)
    )
    if document is None:
        return None
    unsupported = sum(1 for claim in document.claims if claim.validation_status == "unsupported")
    return {
        "id": document.id,
        "document_type": document.document_type,
        "title": document.title,
        "version": document.version,
        "mime_type": document.mime_type,
        "body_text": document.body_text,
        "approval_status": document.approval_status,
        "unsupported_claim_count": unsupported,
    }


def preparation_payload(db: Session, preparation: ApplicationPreparation) -> dict:
    job = get_job(db, preparation.job_id)
    version = _current_version_row(db, preparation)
    questions = []
    claims = []
    analysis = {}
    tailored = None
    letter = None
    if version is not None:
        analysis = version.analysis_snapshot or {}
        questions = version.questions_snapshot or []
        tailored = _document_summary(db, version.tailored_cv_document_id)
        letter = _document_summary(db, version.cover_letter_document_id)
        for document_id in (version.tailored_cv_document_id, version.cover_letter_document_id):
            if document_id is None:
                continue
            document = db.scalar(
                select(Document)
                .options(selectinload(Document.claims))
                .where(Document.id == document_id)
            )
            if document is None:
                continue
            claims.extend(
                {
                    "claim_text": claim.claim_text,
                    "claim_kind": claim.claim_kind,
                    "validation_status": claim.validation_status,
                }
                for claim in document.claims
            )
    else:
        analysis = analyze_job_for_preparation(db, preparation.job_id)
        profile = get_or_create_profile(db)
        questions = build_questions(profile, analysis)
    return {
        "id": preparation.id,
        "candidate_id": preparation.candidate_id,
        "job_id": preparation.job_id,
        "application_id": preparation.application_id,
        "status": preparation.status,
        "current_version": preparation.current_version,
        "profile_snapshot_hash": preparation.profile_snapshot_hash,
        "job_snapshot_hash": preparation.job_snapshot_hash,
        "submitted_externally": False,
        "allowed_next_statuses": allowed_next_statuses(preparation.status),
        "disclaimer": DISCLAIMER,
        "job": {
            "id": str(job.id),
            "title": job.title,
            "company_name": job.company_name,
            "location_text": job.location_text,
            "original_description": job.original_description,
            "status": job.status,
        },
        "analysis": analysis,
        "questions": questions,
        "tailored_cv": tailored,
        "cover_letter": letter,
        "claims": claims,
        "versions": [item.version for item in preparation.versions],
        "created_at": preparation.created_at,
        "updated_at": preparation.updated_at,
    }


def queue_preparation_run(
    db: Session, preparation_id: UUID
) -> tuple[ApplicationPreparationRun, bool]:
    preparation = get_preparation(db, preparation_id)
    active = db.scalar(
        select(ApplicationPreparationRun)
        .where(
            ApplicationPreparationRun.preparation_id == preparation.id,
            ApplicationPreparationRun.status.in_(ACTIVE_STATUSES),
        )
        .order_by(ApplicationPreparationRun.created_at.desc())
    )
    if active is not None:
        return active, False
    if not can_transition(preparation.status, "preparing") and preparation.status != "preparing":
        raise AppError(
            409,
            "INVALID_STATUS_TRANSITION",
            "That preparation status change is not allowed.",
        )
    preparation.status = "preparing"
    preparation.submitted_externally = False
    preparation.updated_at = _now()
    run = ApplicationPreparationRun(
        preparation_id=preparation.id,
        candidate_id=preparation.candidate_id,
        job_id=preparation.job_id,
        status="queued",
        trigger_type="manual",
        prompt_name=PROMPT_NAME,
        prompt_version=PROMPT_VERSION,
        schema_version=PREPARATION_SCHEMA_VERSION,
        usage_metadata={},
        evidence_snapshot=[],
        output_document_ids=[],
        submitted_externally=False,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run, True


def get_preparation_run(db: Session, run_id: UUID) -> ApplicationPreparationRun:
    run = db.get(ApplicationPreparationRun, run_id)
    if run is None:
        raise AppError(
            404, "PREPARATION_RUN_NOT_FOUND", "The requested preparation run does not exist."
        )
    return run


def _ensure_job_analysis(db: Session, job_id: UUID) -> None:
    _run, requirements = get_current_requirements(db, job_id)
    if requirements:
        return
    extraction, created = queue_job_analysis(db, job_id)
    if created or extraction.status in {"queued", "running"}:
        execute_extraction_run(extraction.id)


def _previous_user_answers(db: Session, preparation: ApplicationPreparation) -> dict[str, str]:
    if preparation.current_version <= 0:
        return {}
    rows = db.scalars(
        select(ApplicationPreparationAnswer).where(
            ApplicationPreparationAnswer.preparation_id == preparation.id,
            ApplicationPreparationAnswer.version == preparation.current_version,
            ApplicationPreparationAnswer.status == "answered_by_user",
        )
    )
    return {row.question_key: row.answer_text or "" for row in rows if row.answer_text}


def execute_preparation_run(run_id: UUID) -> None:
    db = SessionLocal()
    try:
        run = db.get(ApplicationPreparationRun, run_id)
        if run is None:
            logger.warning("Preparation run %s disappeared before execution", run_id)
            return
        if run.status in TERMINAL_STATUSES:
            return
        preparation = db.get(ApplicationPreparation, run.preparation_id)
        if preparation is None:
            return
        profile = get_or_create_profile(db)
        profile_hash_before = profile_facts_hash(profile)
        run.status = "running"
        run.started_at = _now()
        run.submitted_externally = False
        db.commit()

        _ensure_job_analysis(db, run.job_id)
        analysis = analyze_job_for_preparation(db, run.job_id)
        evidence = collect_verified_evidence(profile)
        provider = get_llm_provider()
        try:
            cv_result, cv_meta = tailor_cv(
                provider, profile=profile, analysis=analysis, evidence=evidence
            )
            letter_result, letter_meta = draft_cover_letter(
                provider, profile=profile, analysis=analysis, evidence=evidence
            )
        except LLMProviderError as exc:
            db.rollback()
            run = db.get(ApplicationPreparationRun, run_id)
            preparation = db.get(ApplicationPreparation, run.preparation_id) if run else None
            if run is None:
                return
            run.status = "failed"
            run.provider = provider.name
            run.error_code = exc.code
            run.error_summary = exc.message
            run.submitted_externally = False
            run.completed_at = _now()
            if preparation is not None:
                preparation.status = "draft" if preparation.current_version else "not_started"
                preparation.submitted_externally = False
            db.commit()
            logger.info("Preparation run %s failed with %s", run_id, exc.code)
            return

        previous_answers = _previous_user_answers(db, preparation)
        questions = build_questions(profile, analysis, previous_answers)
        master = latest_master_cv(db, profile.id)
        master_hash = None
        if master is not None:
            master_hash = file_sha256(read_bytes(master.storage_key))
        cv_doc = persist_pdf_document(
            db,
            candidate_id=profile.id,
            job_id=run.job_id,
            preparation_id=preparation.id,
            run_id=run.id,
            document_type="tailored_cv",
            title=cv_result.title,
            body=cv_result.body,
            claims=cv_meta["claims"],
        )
        letter_doc = persist_pdf_document(
            db,
            candidate_id=profile.id,
            job_id=run.job_id,
            preparation_id=preparation.id,
            run_id=run.id,
            document_type="cover_letter",
            title=letter_result.title,
            body=letter_result.body,
            claims=letter_meta["claims"],
        )
        next_version = preparation.current_version + 1
        version = ApplicationPreparationVersion(
            preparation_id=preparation.id,
            version=next_version,
            tailored_cv_document_id=cv_doc.id,
            cover_letter_document_id=letter_doc.id,
            master_cv_document_id=master.id if master is not None else None,
            master_cv_sha256=master_hash,
            analysis_snapshot=analysis,
            questions_snapshot=questions,
            profile_snapshot_hash=profile_hash_before,
        )
        db.add(version)
        db.flush()
        for question in questions:
            db.add(
                ApplicationPreparationAnswer(
                    preparation_id=preparation.id,
                    version=next_version,
                    question_key=question["question_key"],
                    question_text=question["question_text"],
                    status=question["status"],
                    answer_text=question.get("answer_text"),
                    source_evidence_ref=question.get("source_evidence_ref"),
                )
            )
        profile_after = get_or_create_profile(db)
        if profile_facts_hash(profile_after) != profile_hash_before:
            raise RuntimeError("Preparation changed the saved profile.")
        if master is not None:
            current_hash = file_sha256(read_bytes(master.storage_key))
            if current_hash != master_hash:
                raise RuntimeError("Preparation changed the master CV.")
        preparation.current_version = next_version
        preparation.status = "draft"
        preparation.profile_snapshot_hash = profile_hash_before
        preparation.job_snapshot_hash = analysis.get("job_snapshot_hash")
        preparation.submitted_externally = False
        preparation.updated_at = _now()
        run.status = "succeeded"
        run.provider = cv_meta["provider"]
        run.model_name = cv_meta["model_name"]
        run.model_version = cv_meta["model_version"]
        run.usage_metadata = cv_meta["usage"]
        run.evidence_snapshot = [
            {"id": item.id, "label": item.label, "text": item.text} for item in evidence
        ]
        run.output_document_ids = [str(cv_doc.id), str(letter_doc.id)]
        run.submitted_externally = False
        run.error_code = None
        run.error_summary = None
        run.completed_at = _now()
        db.commit()
        logger.info("Preparation run %s stored version %s", run.id, next_version)
    except Exception:
        db.rollback()
        run = db.get(ApplicationPreparationRun, run_id)
        if run is not None and run.status not in TERMINAL_STATUSES:
            run.status = "failed"
            run.error_code = "PREPARATION_FAILED"
            run.error_summary = "The preparation run failed."
            run.submitted_externally = False
            run.completed_at = _now()
            preparation = db.get(ApplicationPreparation, run.preparation_id)
            if preparation is not None:
                preparation.status = "draft" if preparation.current_version else "not_started"
                preparation.submitted_externally = False
            db.commit()
        logger.exception("Preparation run %s failed unexpectedly", run_id)
    finally:
        db.close()


def compare_preparation(db: Session, preparation_id: UUID) -> dict:
    preparation = get_preparation(db, preparation_id)
    version = _current_version_row(db, preparation)
    master = latest_master_cv(db, preparation.candidate_id)
    master_payload = None
    master_unchanged = True
    if master is not None:
        current_hash = file_sha256(read_bytes(master.storage_key))
        stored_hash = version.master_cv_sha256 if version is not None else current_hash
        master_unchanged = stored_hash == current_hash
        master_payload = {
            "id": str(master.id),
            "title": master.title,
            "version": master.version,
            "extracted_text": master.extracted_text,
            "mime_type": master.mime_type,
            "sha256": current_hash,
        }
    tailored_payload = None
    if version is not None and version.tailored_cv_document_id is not None:
        tailored = db.get(Document, version.tailored_cv_document_id)
        if tailored is not None:
            tailored_payload = {
                "id": str(tailored.id),
                "title": tailored.title,
                "version": tailored.version,
                "body_text": tailored.body_text,
                "mime_type": tailored.mime_type,
            }
    return {
        "master_cv": master_payload,
        "tailored_cv": tailored_payload,
        "master_unchanged": master_unchanged,
        "submitted_externally": False,
    }


def patch_answers(db: Session, preparation_id: UUID, answers: list[dict]) -> ApplicationPreparation:
    preparation = get_preparation(db, preparation_id)
    if preparation.current_version <= 0:
        raise AppError(409, "PREPARATION_NOT_READY", "Generate a draft before saving answers.")
    version = _current_version_row(db, preparation)
    if version is None:
        raise AppError(409, "PREPARATION_NOT_READY", "Generate a draft before saving answers.")
    rows = {
        row.question_key: row
        for row in db.scalars(
            select(ApplicationPreparationAnswer).where(
                ApplicationPreparationAnswer.preparation_id == preparation.id,
                ApplicationPreparationAnswer.version == preparation.current_version,
            )
        )
    }
    snapshot = list(version.questions_snapshot or [])
    by_key = {item.get("question_key"): item for item in snapshot}
    for item in answers:
        key = item["question_key"]
        text = item["answer_text"].strip()
        row = rows.get(key)
        if row is None:
            raise AppError(422, "VALIDATION_ERROR", "Unknown preparation question.")
        row.status = "answered_by_user"
        row.answer_text = text
        row.updated_at = _now()
        if key in by_key:
            by_key[key]["status"] = "answered_by_user"
            by_key[key]["answer_text"] = text
    version.questions_snapshot = snapshot
    preparation.updated_at = _now()
    db.commit()
    return get_preparation(db, preparation.id)


def transition_preparation(
    db: Session, preparation_id: UUID, target: str
) -> ApplicationPreparation:
    if target in FORBIDDEN_STATUSES or target not in PREPARATION_STATUSES:
        raise AppError(422, "VALIDATION_ERROR", "Unknown preparation status.")
    preparation = get_preparation(db, preparation_id)
    if not can_transition(preparation.status, target):
        raise AppError(
            409,
            "INVALID_STATUS_TRANSITION",
            "That preparation status change is not allowed.",
        )
    if target in {"ready_for_review", "ready"} and preparation.current_version <= 0:
        raise AppError(409, "PREPARATION_NOT_READY", "Generate a draft before review.")
    preparation.status = target
    preparation.submitted_externally = False
    preparation.updated_at = _now()
    db.commit()
    return get_preparation(db, preparation.id)


def download_preparation_pdf(
    db: Session, preparation_id: UUID, document_id: UUID
) -> tuple[Document, bytes]:
    preparation = get_preparation(db, preparation_id)
    document = db.get(Document, document_id)
    if (
        document is None
        or document.candidate_id != preparation.candidate_id
        or document.job_id != preparation.job_id
        or document.document_type not in {"tailored_cv", "cover_letter"}
    ):
        raise AppError(404, "DOCUMENT_NOT_FOUND", "The requested document does not exist.")
    return document, read_bytes(document.storage_key)


def list_versions(db: Session, preparation_id: UUID) -> list[ApplicationPreparationVersion]:
    preparation = get_preparation(db, preparation_id)
    return list(preparation.versions)
