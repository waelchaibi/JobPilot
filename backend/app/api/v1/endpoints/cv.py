from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.modules.profile import cv as cv_service
from app.modules.search.schemas import CvExtractionRead, CvVerifyRequest

router = APIRouter()


def _read(run) -> CvExtractionRead:
    return CvExtractionRead(
        id=run.id,
        document_id=run.document_id,
        status=run.status,
        extracted_facts=run.extracted_facts,
        verified=run.verified,
        verified_at=run.verified_at,
        error_summary=run.error_summary,
        error_code=run.error_code,
        provider=run.provider,
        model_name=run.model_name,
        authoritative=bool(run.verified),
    )


@router.post("/profile/cv/{document_id}/extract", response_model=CvExtractionRead)
def extract_cv(document_id: UUID, db: Session = Depends(get_db)) -> CvExtractionRead:
    return _read(cv_service.queue_cv_extraction(db, document_id))


@router.get("/profile/cv/{document_id}/extraction", response_model=CvExtractionRead)
def get_latest_cv_extraction(document_id: UUID, db: Session = Depends(get_db)) -> CvExtractionRead:
    run = cv_service.latest_cv_extraction(db, document_id)
    if run is None:
        from app.core.errors import AppError

        raise AppError(404, "CV_EXTRACTION_NOT_FOUND", "No CV extraction exists for this document.")
    return _read(run)


@router.post("/profile/cv/extractions/{run_id}/verify", response_model=CvExtractionRead)
def verify_cv(
    run_id: UUID, payload: CvVerifyRequest, db: Session = Depends(get_db)
) -> CvExtractionRead:
    return _read(cv_service.verify_cv_extraction(db, run_id, payload))


@router.post("/profile/cv/extractions/{run_id}/reject", response_model=CvExtractionRead)
def reject_cv(run_id: UUID, db: Session = Depends(get_db)) -> CvExtractionRead:
    return _read(cv_service.reject_cv_extraction(db, run_id))
