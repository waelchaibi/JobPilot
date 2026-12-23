from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.modules.jobs import analysis, service
from app.modules.jobs.models import ExtractionRun
from app.modules.jobs.schemas import (
    ExtractedJobFields,
    ExtractionRunCollection,
    ExtractionRunRead,
    JobAnalyzeAccepted,
    JobCollectionPage,
    JobDismissRequest,
    JobImportRequest,
    JobImportResponse,
    JobListItem,
    JobPatch,
    JobRead,
    JobRequirementRead,
    JobRequirementsRead,
)

router = APIRouter()


def _extraction_version(run: ExtractionRun | None, requirements: list) -> str | None:
    if requirements:
        return requirements[0].extraction_version
    if run is None:
        return None
    return f"{run.prompt_name}_{run.prompt_version}/schema_{run.schema_version}"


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
    minimum_score: float | None = Query(default=None, ge=0, le=100),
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
        minimum_score=minimum_score,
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


@router.post(
    "/jobs/{job_id}/analyze",
    response_model=JobAnalyzeAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def analyze_job(
    job_id: UUID, background_tasks: BackgroundTasks, db: Session = Depends(get_db)
) -> JobAnalyzeAccepted:
    run, created = analysis.queue_job_analysis(db, job_id)
    if created:
        background_tasks.add_task(analysis.execute_extraction_run, run.id)
    return JobAnalyzeAccepted(run_id=run.id, job_id=job_id, status=run.status)


@router.get("/jobs/{job_id}/requirements", response_model=JobRequirementsRead)
def get_job_requirements(job_id: UUID, db: Session = Depends(get_db)) -> JobRequirementsRead:
    run, requirements = analysis.get_current_requirements(db, job_id)
    extracted = ExtractedJobFields()
    if run is not None and run.output_snapshot:
        extracted = ExtractedJobFields.model_validate(run.output_snapshot)
    return JobRequirementsRead(
        job_id=job_id,
        extraction_run_id=run.id if run is not None else None,
        extraction_version=_extraction_version(run, requirements),
        extracted=extracted,
        requirements=[JobRequirementRead.model_validate(item) for item in requirements],
    )


@router.get("/jobs/{job_id}/extraction-runs", response_model=ExtractionRunCollection)
def list_job_extraction_runs(
    job_id: UUID, db: Session = Depends(get_db)
) -> ExtractionRunCollection:
    runs = analysis.list_extraction_runs(db, job_id)
    return ExtractionRunCollection(
        items=[ExtractionRunRead.model_validate(item) for item in runs],
        total=len(runs),
    )


@router.get("/jobs/{job_id}/extraction-runs/{run_id}", response_model=ExtractionRunRead)
def get_job_extraction_run(
    job_id: UUID, run_id: UUID, db: Session = Depends(get_db)
) -> ExtractionRunRead:
    run: ExtractionRun = analysis.get_extraction_run(db, job_id, run_id)
    return ExtractionRunRead.model_validate(run)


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
