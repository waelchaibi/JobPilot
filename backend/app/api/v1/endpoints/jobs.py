from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.modules.jobs import service
from app.modules.jobs.schemas import (
    JobCollectionPage,
    JobDismissRequest,
    JobImportRequest,
    JobImportResponse,
    JobListItem,
    JobPatch,
    JobRead,
)

router = APIRouter()


@router.get("/jobs", response_model=JobCollectionPage)
def list_jobs(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    country: str | None = None,
    location: str | None = None,
    role: str | None = None,
    contract_type: str | None = None,
    seniority: str | None = None,
    source_id: UUID | None = None,
    published_after: datetime | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    sort: str = Query(default="first_seen_at"),
    order: str = Query(default="desc"),
    db: Session = Depends(get_db),
) -> JobCollectionPage:
    items, total = service.list_jobs(
        db,
        skip=skip,
        limit=limit,
        country=country,
        location=location,
        role=role,
        contract_type=contract_type,
        seniority=seniority,
        source_id=source_id,
        published_after=published_after,
        status=status_filter,
        sort=sort,
        order=order,
    )
    return JobCollectionPage(
        items=[JobListItem.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.post("/jobs/import", response_model=JobImportResponse)
def import_job(
    payload: JobImportRequest, response: Response, db: Session = Depends(get_db)
) -> JobImportResponse:
    job, created = service.import_job(db, payload)
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return JobImportResponse(created=created, job=JobRead.model_validate(job))


@router.get("/jobs/{job_id}", response_model=JobRead)
def get_job(job_id: UUID, db: Session = Depends(get_db)) -> JobRead:
    return JobRead.model_validate(service.get_job(db, job_id))


@router.patch("/jobs/{job_id}", response_model=JobRead)
def patch_job(job_id: UUID, payload: JobPatch, db: Session = Depends(get_db)) -> JobRead:
    return JobRead.model_validate(service.patch_job(db, job_id, payload))


@router.post("/jobs/{job_id}/shortlist", response_model=JobRead)
def shortlist_job(job_id: UUID, db: Session = Depends(get_db)) -> JobRead:
    return JobRead.model_validate(service.shortlist_job(db, job_id))


@router.post("/jobs/{job_id}/dismiss", response_model=JobRead)
def dismiss_job(
    job_id: UUID,
    payload: JobDismissRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> JobRead:
    return JobRead.model_validate(service.dismiss_job(db, job_id, payload or JobDismissRequest()))
