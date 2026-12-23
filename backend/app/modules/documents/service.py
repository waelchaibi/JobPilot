from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.ai.drafting.schema import DRAFT_SCHEMA_VERSION
from app.ai.drafting.service import draft_application_materials
from app.ai.prompts.loader import DRAFT_APPLICATION_PROMPT_NAME, DRAFT_APPLICATION_PROMPT_VERSION
from app.ai.providers.base import LLMProviderError
from app.ai.providers.factory import get_llm_provider
from app.config import get_settings
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.modules.applications.models import Application
from app.modules.documents.claims import validate_draft_claims
from app.modules.documents.evidence import (
    collect_profile_evidence,
    map_requirements_to_evidence,
    render_evidence_block,
)
from app.modules.documents.models import Document, DocumentClaim, GenerationRun
from app.modules.documents.schemas import UPLOAD_DOCUMENT_TYPES
from app.modules.documents.storage import (
    extract_text,
    new_storage_key,
    read_bytes,
    validate_upload,
    write_bytes,
)
from app.modules.jobs.analysis import get_current_requirements
from app.modules.jobs.service import get_job
from app.modules.profile.service import get_or_create_profile

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = {"queued", "running"}
TERMINAL_STATUSES = {"succeeded", "failed"}


def _now() -> datetime:
    return datetime.now(UTC)


def _document_query():
    return select(Document).options(selectinload(Document.claims))


def _unsupported_count(document: Document) -> int:
    return sum(1 for claim in document.claims if claim.validation_status == "unsupported")


def list_documents(
    db: Session,
    *,
    skip: int,
    limit: int,
    job_id: UUID | None = None,
    document_type: str | None = None,
) -> tuple[list[Document], int]:
    profile = get_or_create_profile(db)
    filters = [Document.candidate_id == profile.id]
    if job_id is not None:
        filters.append(Document.job_id == job_id)
    if document_type is not None:
        filters.append(Document.document_type == document_type)
    total = db.scalar(select(func.count()).select_from(Document).where(*filters))
    items = list(
        db.scalars(
            _document_query()
            .where(*filters)
            .order_by(Document.created_at.desc(), Document.version.desc())
            .offset(skip)
            .limit(limit)
        )
    )
    return items, int(total or 0)


def get_document(db: Session, document_id: UUID) -> Document:
    profile = get_or_create_profile(db)
    document = db.scalar(
        _document_query().where(Document.id == document_id, Document.candidate_id == profile.id)
    )
    if document is None:
        raise AppError(404, "DOCUMENT_NOT_FOUND", "The requested document does not exist.")
    return document


def upload_document(
    db: Session,
    *,
    filename: str,
    mime_type: str | None,
    payload: bytes,
    document_type: str,
    title: str | None,
) -> Document:
    if document_type not in UPLOAD_DOCUMENT_TYPES:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Uploaded documents must be base_cv, portfolio, or other.",
        )
    settings = get_settings()
    safe_name, detected_mime = validate_upload(
        filename=filename,
        mime_type=mime_type,
        payload=payload,
        max_bytes=settings.document_max_bytes,
    )
    profile = get_or_create_profile(db)
    family_id = uuid.uuid4()
    latest = db.scalar(
        select(func.max(Document.version)).where(
            Document.candidate_id == profile.id,
            Document.document_type == document_type,
            Document.generated_by_ai.is_(False),
            Document.original_filename == safe_name,
        )
    )
    version = int(latest or 0) + 1
    if latest:
        previous = db.scalar(
            select(Document)
            .where(
                Document.candidate_id == profile.id,
                Document.document_type == document_type,
                Document.generated_by_ai.is_(False),
                Document.original_filename == safe_name,
            )
            .order_by(Document.version.desc())
        )
        if previous is not None:
            family_id = previous.family_id
    extension = "." + safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ""
    if detected_mime == "application/pdf":
        extension = ".pdf"
    elif detected_mime == "text/markdown":
        extension = ".md"
    else:
        extension = ".txt"
    storage_key = new_storage_key(extension)
    write_bytes(storage_key, payload)
    document = Document(
        candidate_id=profile.id,
        family_id=family_id,
        document_type=document_type,
        title=(title or safe_name).strip() or safe_name,
        storage_key=storage_key,
        mime_type=detected_mime,
        original_filename=safe_name,
        size_bytes=len(payload),
        version=version,
        generated_by_ai=False,
        approval_status="uploaded",
        extracted_text=extract_text(payload, detected_mime),
    )
    db.add(document)
    db.commit()
    logger.info("Stored uploaded document %s version %s", document.id, document.version)
    return get_document(db, document.id)


def retrieve_evidence(db: Session, job_id: UUID | None) -> dict:
    profile = get_or_create_profile(db)
    items = collect_profile_evidence(profile)
    requirement_map: list[dict] = []
    if job_id is not None:
        job = get_job(db, job_id)
        _run, requirements = get_current_requirements(db, job.id)
        requirement_map = map_requirements_to_evidence(requirements, items)
    return {
        "job_id": job_id,
        "items": items,
        "requirement_map": requirement_map,
        "uploaded_documents_are_untrusted": True,
    }


def _latest_family_version(
    db: Session, candidate_id: UUID, job_id: UUID, document_type: str
) -> Document | None:
    return db.scalar(
        select(Document)
        .where(
            Document.candidate_id == candidate_id,
            Document.job_id == job_id,
            Document.document_type == document_type,
            Document.generated_by_ai.is_(True),
        )
        .order_by(Document.version.desc(), Document.created_at.desc())
    )


def queue_generation(db: Session, job_id: UUID) -> tuple[GenerationRun, bool]:
    job = get_job(db, job_id)
    profile = get_or_create_profile(db)
    active = db.scalar(
        select(GenerationRun)
        .where(GenerationRun.job_id == job_id, GenerationRun.status.in_(ACTIVE_STATUSES))
        .order_by(GenerationRun.created_at.desc())
    )
    if active is not None:
        return active, False
    run = GenerationRun(
        candidate_id=profile.id,
        job_id=job.id,
        status="queued",
        trigger_type="manual",
        prompt_name=DRAFT_APPLICATION_PROMPT_NAME,
        prompt_version=DRAFT_APPLICATION_PROMPT_VERSION,
        schema_version=DRAFT_SCHEMA_VERSION,
        usage_metadata={},
        evidence_snapshot=[],
        output_document_ids=[],
        submitted_externally=False,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    logger.info("Queued generation run %s for job %s", run.id, job_id)
    return run, True


def get_generation_run(db: Session, run_id: UUID) -> GenerationRun:
    run = db.get(GenerationRun, run_id)
    if run is None:
        raise AppError(
            404, "GENERATION_RUN_NOT_FOUND", "The requested generation run does not exist."
        )
    return run


def _persist_generated_document(
    db: Session,
    *,
    profile_id: UUID,
    job_id: UUID,
    run_id: UUID,
    document_type: str,
    title: str,
    body: str,
    claims: list,
) -> Document:
    previous = _latest_family_version(db, profile_id, job_id, document_type)
    family_id = previous.family_id if previous is not None else uuid.uuid4()
    application_id = db.scalar(
        select(Application.id).where(
            Application.candidate_id == profile_id, Application.job_id == job_id
        )
    )
    version = 1 if previous is None else previous.version + 1
    storage_key = new_storage_key(".txt")
    payload = body.encode("utf-8")
    write_bytes(storage_key, payload)
    document = Document(
        candidate_id=profile_id,
        job_id=job_id,
        application_id=application_id,
        family_id=family_id,
        document_type=document_type,
        title=title,
        storage_key=storage_key,
        mime_type="text/plain",
        original_filename=f"{document_type}-v{version}.txt",
        size_bytes=len(payload),
        version=version,
        generated_by_ai=True,
        approval_status="draft",
        body_text=body,
        generation_run_id=run_id,
    )
    db.add(document)
    db.flush()
    for check in claims:
        evidence_id = None
        evidence_ref_id = None
        try:
            if check.evidence_id:
                evidence_id = UUID(str(check.evidence_id))
        except ValueError:
            evidence_id = None
        try:
            if check.evidence_ref_id:
                evidence_ref_id = UUID(str(check.evidence_ref_id))
        except ValueError:
            evidence_ref_id = None
        db.add(
            DocumentClaim(
                document_id=document.id,
                claim_text=check.claim_text,
                claim_kind=check.claim_kind,
                evidence_id=evidence_id,
                evidence_ref_type=check.evidence_ref_type,
                evidence_ref_id=evidence_ref_id,
                validation_status=check.validation_status,
            )
        )
    return document


def execute_generation_run(run_id: UUID) -> None:
    db = SessionLocal()
    try:
        run = db.get(GenerationRun, run_id)
        if run is None:
            logger.warning("Generation run %s disappeared before execution", run_id)
            return
        if run.status in TERMINAL_STATUSES:
            return
        job = get_job(db, run.job_id)
        profile = get_or_create_profile(db)
        run.status = "running"
        run.started_at = _now()
        run.submitted_externally = False
        db.commit()

        evidence = collect_profile_evidence(profile)
        _extraction, requirements = get_current_requirements(db, job.id)
        uploaded = db.scalar(
            select(Document)
            .where(
                Document.candidate_id == profile.id,
                Document.generated_by_ai.is_(False),
                Document.document_type == "base_cv",
            )
            .order_by(Document.created_at.desc())
        )
        context = {
            "job_title": job.title,
            "company_name": job.company_name,
            "job_description": job.original_description,
            "requirements": [
                {"name": item.name, "normalized_name": item.normalized_name}
                for item in requirements
            ],
            "evidence": [
                {
                    "id": item.id,
                    "entity_type": item.entity_type,
                    "label": item.label,
                    "text": item.text,
                }
                for item in evidence
            ],
        }
        provider = get_llm_provider()
        try:
            draft, metadata = draft_application_materials(
                provider,
                job_description=job.original_description,
                evidence_block=render_evidence_block(evidence),
                context=context,
                uploaded_document_text=uploaded.extracted_text if uploaded is not None else None,
            )
        except LLMProviderError as exc:
            db.rollback()
            run = db.get(GenerationRun, run_id)
            if run is None:
                return
            run.status = "failed"
            run.provider = provider.name
            run.error_code = exc.code
            run.error_summary = exc.message
            run.submitted_externally = False
            run.completed_at = _now()
            db.commit()
            logger.info("Generation run %s failed with %s", run_id, exc.code)
            return

        run = db.get(GenerationRun, run_id)
        if run is None:
            return
        cv_body = draft.cv_body
        if draft.cv_suggestions:
            cv_body = (
                cv_body
                + "\n\nSuggestions:\n"
                + "\n".join(f"- {item}" for item in draft.cv_suggestions)
            )
        listed = list(draft.claims)
        cv_claims = validate_draft_claims(listed, cv_body, evidence)
        letter_claims = validate_draft_claims(listed, draft.cover_letter_body, evidence)
        cv_doc = _persist_generated_document(
            db,
            profile_id=profile.id,
            job_id=job.id,
            run_id=run.id,
            document_type="tailored_cv",
            title=draft.cv_title,
            body=cv_body,
            claims=cv_claims,
        )
        letter_doc = _persist_generated_document(
            db,
            profile_id=profile.id,
            job_id=job.id,
            run_id=run.id,
            document_type="cover_letter",
            title=draft.cover_letter_title,
            body=draft.cover_letter_body,
            claims=letter_claims,
        )
        run.status = "succeeded"
        run.provider = metadata["provider"]
        run.model_name = metadata["model_name"]
        run.model_version = metadata["model_version"]
        run.usage_metadata = metadata["usage"]
        run.evidence_snapshot = context["evidence"]
        run.output_document_ids = [str(cv_doc.id), str(letter_doc.id)]
        run.submitted_externally = False
        run.error_code = None
        run.error_summary = None
        run.completed_at = _now()
        db.commit()
        logger.info("Generation run %s stored draft documents for job %s", run.id, job.id)
    except Exception:
        db.rollback()
        run = db.get(GenerationRun, run_id)
        if run is not None and run.status not in TERMINAL_STATUSES:
            run.status = "failed"
            run.error_code = "GENERATION_FAILED"
            run.error_summary = "The generation run failed."
            run.submitted_externally = False
            run.completed_at = _now()
            db.commit()
        logger.exception("Generation run %s failed unexpectedly", run_id)
    finally:
        db.close()


def approve_document(db: Session, document_id: UUID, acknowledge_unsupported: bool) -> Document:
    document = get_document(db, document_id)
    if not document.generated_by_ai or document.approval_status != "draft":
        raise AppError(409, "DOCUMENT_NOT_DRAFT", "Only generated drafts can be approved.")
    unsupported = _unsupported_count(document)
    if unsupported and not acknowledge_unsupported:
        raise AppError(
            409,
            "UNSUPPORTED_CLAIMS_UNACKNOWLEDGED",
            "Approve only after reviewing flagged unsupported claims.",
        )
    document.approval_status = "approved"
    db.commit()
    logger.info("Approved draft document %s without external submission", document.id)
    return get_document(db, document.id)


def reject_document(db: Session, document_id: UUID) -> Document:
    document = get_document(db, document_id)
    if not document.generated_by_ai or document.approval_status != "draft":
        raise AppError(409, "DOCUMENT_NOT_DRAFT", "Only generated drafts can be rejected.")
    document.approval_status = "rejected"
    db.commit()
    logger.info("Rejected draft document %s", document.id)
    return get_document(db, document.id)


def download_document(db: Session, document_id: UUID) -> tuple[Document, bytes]:
    document = get_document(db, document_id)
    return document, read_bytes(document.storage_key)


def document_read_payload(document: Document) -> dict:
    return {
        "unsupported_claim_count": _unsupported_count(document),
        "submitted_externally": False,
    }
