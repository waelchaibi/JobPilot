"""Append preparation document versions. Never overwrite earlier files."""

from __future__ import annotations

import uuid
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.documents.models import Document, DocumentClaim
from app.modules.documents.storage import new_storage_key, write_bytes
from app.modules.preparation.models import ApplicationPreparationVersion
from app.modules.preparation.render import render_text_pdf


def latest_generated_document(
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


def persist_pdf_document(
    db: Session,
    *,
    candidate_id: UUID,
    job_id: UUID,
    preparation_id: UUID,
    run_id: UUID | None = None,
    document_type: str,
    title: str,
    body: str,
    claims: list,
) -> Document:
    previous = latest_generated_document(db, candidate_id, job_id, document_type)
    family_id = previous.family_id if previous is not None else uuid.uuid4()
    version = 1 if previous is None else previous.version + 1
    pdf = render_text_pdf(title, body)
    storage_key = new_storage_key(".pdf")
    write_bytes(storage_key, pdf)
    document = Document(
        candidate_id=candidate_id,
        job_id=job_id,
        preparation_id=preparation_id,
        family_id=family_id,
        document_type=document_type,
        title=title,
        storage_key=storage_key,
        mime_type="application/pdf",
        original_filename=f"{document_type}-v{version}.pdf",
        size_bytes=len(pdf),
        version=version,
        generated_by_ai=True,
        approval_status="draft",
        body_text=body,
        extracted_text=body,
        generation_run_id=None,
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


def latest_master_cv(db: Session, candidate_id: UUID) -> Document | None:
    return db.scalar(
        select(Document)
        .where(
            Document.candidate_id == candidate_id,
            Document.document_type == "base_cv",
            Document.generated_by_ai.is_(False),
        )
        .order_by(Document.created_at.desc(), Document.version.desc())
    )


def get_version(
    db: Session, preparation_id: UUID, version: int
) -> ApplicationPreparationVersion | None:
    return db.scalar(
        select(ApplicationPreparationVersion).where(
            ApplicationPreparationVersion.preparation_id == preparation_id,
            ApplicationPreparationVersion.version == version,
        )
    )
