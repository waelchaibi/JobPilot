from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.modules.documents import service
from app.modules.documents.schemas import (
    DocumentApproveRequest,
    DocumentCollection,
    DocumentGenerateAccepted,
    DocumentGenerateRequest,
    DocumentListItem,
    DocumentRead,
    EvidenceItemRead,
    EvidenceRetrievalRead,
    GenerationRunRead,
)
from app.modules.documents.storage import sanitize_filename
from app.workers.enqueue import enqueue_generation

router = APIRouter()


def _document_read(document) -> DocumentRead:
    payload = DocumentRead.model_validate(document)
    extra = service.document_read_payload(document)
    return payload.model_copy(update=extra)


def _document_list_item(document) -> DocumentListItem:
    payload = DocumentListItem.model_validate(document)
    extra = service.document_read_payload(document)
    return payload.model_copy(
        update={
            "unsupported_claim_count": extra["unsupported_claim_count"],
            "submitted_externally": False,
        }
    )


@router.get("/documents", response_model=DocumentCollection)
def list_documents(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    job_id: UUID | None = None,
    document_type: str | None = None,
    db: Session = Depends(get_db),
) -> DocumentCollection:
    items, total = service.list_documents(
        db, skip=skip, limit=limit, job_id=job_id, document_type=document_type
    )
    return DocumentCollection(
        items=[_document_list_item(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.post("/documents/upload", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    document_type: str = Form(default="base_cv"),
    title: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> DocumentRead:
    payload = await file.read()
    document = service.upload_document(
        db,
        filename=file.filename or "upload",
        mime_type=file.content_type,
        payload=payload,
        document_type=document_type,
        title=title,
    )
    return _document_read(document)


@router.post(
    "/documents/generate",
    response_model=DocumentGenerateAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def generate_documents(
    payload: DocumentGenerateRequest, db: Session = Depends(get_db)
) -> DocumentGenerateAccepted:
    run, created = service.queue_generation(db, payload.job_id)
    if created:
        enqueue_generation(run.id)
    return DocumentGenerateAccepted(
        run_id=run.id,
        job_id=payload.job_id,
        status=run.status,
        submitted_externally=False,
    )


@router.get("/documents/generation-runs/{run_id}", response_model=GenerationRunRead)
def get_generation_run(run_id: UUID, db: Session = Depends(get_db)) -> GenerationRunRead:
    return GenerationRunRead.model_validate(service.get_generation_run(db, run_id))


@router.get("/documents/evidence", response_model=EvidenceRetrievalRead)
def get_evidence(
    job_id: UUID | None = None, db: Session = Depends(get_db)
) -> EvidenceRetrievalRead:
    result = service.retrieve_evidence(db, job_id)
    return EvidenceRetrievalRead(
        job_id=result["job_id"],
        items=[EvidenceItemRead.model_validate(item.__dict__) for item in result["items"]],
        requirement_map=result["requirement_map"],
        uploaded_documents_are_untrusted=True,
    )


@router.get("/documents/{document_id}", response_model=DocumentRead)
def get_document(document_id: UUID, db: Session = Depends(get_db)) -> DocumentRead:
    return _document_read(service.get_document(db, document_id))


@router.post("/documents/{document_id}/approve", response_model=DocumentRead)
def approve_document(
    document_id: UUID,
    payload: DocumentApproveRequest | None = None,
    db: Session = Depends(get_db),
) -> DocumentRead:
    body = payload or DocumentApproveRequest()
    return _document_read(
        service.approve_document(db, document_id, body.acknowledge_unsupported_claims)
    )


@router.post("/documents/{document_id}/reject", response_model=DocumentRead)
def reject_document(document_id: UUID, db: Session = Depends(get_db)) -> DocumentRead:
    return _document_read(service.reject_document(db, document_id))


@router.get("/documents/{document_id}/download")
def download_document(document_id: UUID, db: Session = Depends(get_db)) -> Response:
    document, payload = service.download_document(db, document_id)
    filename = sanitize_filename(document.original_filename or f"{document.document_type}.txt")
    return Response(
        content=payload,
        media_type=document.mime_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
