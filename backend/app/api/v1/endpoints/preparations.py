from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.modules.documents.storage import sanitize_filename
from app.modules.preparation import service
from app.modules.preparation.schemas import (
    PreparationAnswersPatch,
    PreparationCollection,
    PreparationCompareRead,
    PreparationListItem,
    PreparationRead,
    PreparationRunAccepted,
    PreparationRunRead,
    PreparationVersionRead,
)
from app.workers.enqueue import enqueue_preparation

router = APIRouter()


@router.post("/jobs/{job_id}/preparations", response_model=PreparationRead)
def create_preparation(job_id: UUID, db: Session = Depends(get_db)) -> PreparationRead:
    preparation = service.get_or_create_preparation(db, job_id)
    return PreparationRead.model_validate(service.preparation_payload(db, preparation))


@router.get("/preparations", response_model=PreparationCollection)
def list_preparations(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    job_id: UUID | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> PreparationCollection:
    rows, total = service.list_preparations(
        db, skip=skip, limit=limit, job_id=job_id, status=status_filter
    )
    return PreparationCollection(
        items=[
            PreparationListItem(
                id=item.id,
                job_id=item.job_id,
                status=item.status,
                current_version=item.current_version,
                title=job.title if job is not None else None,
                company_name=job.company_name if job is not None else None,
                submitted_externally=False,
                updated_at=item.updated_at,
            )
            for item, job in rows
        ],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/preparations/runs/{run_id}", response_model=PreparationRunRead)
def get_preparation_run(run_id: UUID, db: Session = Depends(get_db)) -> PreparationRunRead:
    return PreparationRunRead.model_validate(service.get_preparation_run(db, run_id))


@router.get("/preparations/{preparation_id}", response_model=PreparationRead)
def get_preparation(preparation_id: UUID, db: Session = Depends(get_db)) -> PreparationRead:
    preparation = service.get_preparation(db, preparation_id)
    return PreparationRead.model_validate(service.preparation_payload(db, preparation))


@router.post(
    "/preparations/{preparation_id}/generate",
    response_model=PreparationRunAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def generate_preparation(
    preparation_id: UUID, db: Session = Depends(get_db)
) -> PreparationRunAccepted:
    run, created = service.queue_preparation_run(db, preparation_id)
    if created:
        enqueue_preparation(run.id)
    return PreparationRunAccepted(
        run_id=run.id,
        preparation_id=run.preparation_id,
        job_id=run.job_id,
        status=run.status,
        submitted_externally=False,
    )


@router.get("/preparations/{preparation_id}/versions", response_model=list[PreparationVersionRead])
def list_preparation_versions(
    preparation_id: UUID, db: Session = Depends(get_db)
) -> list[PreparationVersionRead]:
    versions = service.list_versions(db, preparation_id)
    payload = []
    for version in versions:
        payload.append(
            PreparationVersionRead(
                version=version.version,
                tailored_cv=service._document_summary(db, version.tailored_cv_document_id),
                cover_letter=service._document_summary(db, version.cover_letter_document_id),
                analysis=version.analysis_snapshot or {},
                questions=version.questions_snapshot or [],
                created_at=version.created_at,
            )
        )
    return payload


@router.get(
    "/preparations/{preparation_id}/versions/{version}",
    response_model=PreparationVersionRead,
)
def get_preparation_version(
    preparation_id: UUID, version: int, db: Session = Depends(get_db)
) -> PreparationVersionRead:
    service.get_preparation(db, preparation_id)
    row = service.get_version(db, preparation_id, version)
    if row is None:
        from app.core.errors import AppError

        raise AppError(
            404,
            "PREPARATION_VERSION_NOT_FOUND",
            "That preparation version does not exist.",
        )
    return PreparationVersionRead(
        version=row.version,
        tailored_cv=service._document_summary(db, row.tailored_cv_document_id),
        cover_letter=service._document_summary(db, row.cover_letter_document_id),
        analysis=row.analysis_snapshot or {},
        questions=row.questions_snapshot or [],
        created_at=row.created_at,
    )


@router.get("/preparations/{preparation_id}/compare", response_model=PreparationCompareRead)
def compare_preparation(
    preparation_id: UUID, db: Session = Depends(get_db)
) -> PreparationCompareRead:
    return PreparationCompareRead.model_validate(service.compare_preparation(db, preparation_id))


@router.patch("/preparations/{preparation_id}/answers", response_model=PreparationRead)
def patch_preparation_answers(
    preparation_id: UUID,
    payload: PreparationAnswersPatch,
    db: Session = Depends(get_db),
) -> PreparationRead:
    preparation = service.patch_answers(
        db,
        preparation_id,
        [item.model_dump() for item in payload.answers],
    )
    return PreparationRead.model_validate(service.preparation_payload(db, preparation))


@router.post("/preparations/{preparation_id}/review", response_model=PreparationRead)
def review_preparation(preparation_id: UUID, db: Session = Depends(get_db)) -> PreparationRead:
    preparation = service.transition_preparation(db, preparation_id, "ready_for_review")
    return PreparationRead.model_validate(service.preparation_payload(db, preparation))


@router.post("/preparations/{preparation_id}/ready", response_model=PreparationRead)
def ready_preparation(preparation_id: UUID, db: Session = Depends(get_db)) -> PreparationRead:
    preparation = service.transition_preparation(db, preparation_id, "ready")
    return PreparationRead.model_validate(service.preparation_payload(db, preparation))


@router.get("/preparations/{preparation_id}/documents/{document_id}/pdf")
def download_preparation_pdf(
    preparation_id: UUID, document_id: UUID, db: Session = Depends(get_db)
) -> Response:
    document, payload = service.download_preparation_pdf(db, preparation_id, document_id)
    filename = sanitize_filename(document.original_filename or f"{document.document_type}.pdf")
    return Response(
        content=payload,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
