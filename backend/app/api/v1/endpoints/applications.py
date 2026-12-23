from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.modules.applications import service
from app.modules.applications.schemas import (
    ApplicationCollection,
    ApplicationCreate,
    ApplicationEventCollection,
    ApplicationEventCreate,
    ApplicationEventRead,
    ApplicationPatch,
    ApplicationRead,
    FollowUpRequest,
    InterviewPrepAccepted,
    InterviewPrepRunRead,
)
from app.workers.enqueue import enqueue_interview_prep

router = APIRouter()


def _application_read(application, job=None) -> ApplicationRead:
    payload = ApplicationRead.model_validate(application)
    extra = service.application_payload(application, job)
    return payload.model_copy(update=extra)


def _event_read(event) -> ApplicationEventRead:
    return ApplicationEventRead(
        id=event.id,
        application_id=event.application_id,
        event_type=event.event_type,
        description=event.description,
        event_at=event.event_at,
        metadata=event.metadata_json or {},
        created_at=event.created_at,
    )


@router.get("/applications", response_model=ApplicationCollection)
def list_applications(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    job_id: UUID | None = None,
    db: Session = Depends(get_db),
) -> ApplicationCollection:
    items, total = service.list_applications(
        db, skip=skip, limit=limit, status=status_filter, job_id=job_id
    )
    return ApplicationCollection(
        items=[_application_read(application, job) for application, job in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.post("/applications", response_model=ApplicationRead, status_code=status.HTTP_201_CREATED)
def create_application(
    payload: ApplicationCreate, db: Session = Depends(get_db)
) -> ApplicationRead:
    application = service.create_application(db, payload)
    job = service.get_job_for_application(db, application)
    return _application_read(application, job)


@router.get(
    "/applications/interview-prep-runs/{run_id}",
    response_model=InterviewPrepRunRead,
)
def get_interview_prep_run(run_id: UUID, db: Session = Depends(get_db)) -> InterviewPrepRunRead:
    return InterviewPrepRunRead.model_validate(service.get_interview_prep_run(db, run_id))


@router.get("/applications/{application_id}", response_model=ApplicationRead)
def get_application(application_id: UUID, db: Session = Depends(get_db)) -> ApplicationRead:
    application, job = service.get_application_with_job(db, application_id)
    return _application_read(application, job)


@router.patch("/applications/{application_id}", response_model=ApplicationRead)
def patch_application(
    application_id: UUID, payload: ApplicationPatch, db: Session = Depends(get_db)
) -> ApplicationRead:
    application = service.update_application(db, application_id, payload)
    job = service.get_job_for_application(db, application)
    return _application_read(application, job)


@router.get("/applications/{application_id}/events", response_model=ApplicationEventCollection)
def list_application_events(
    application_id: UUID, db: Session = Depends(get_db)
) -> ApplicationEventCollection:
    events = service.list_events(db, application_id)
    return ApplicationEventCollection(
        items=[_event_read(event) for event in events], total=len(events)
    )


@router.post(
    "/applications/{application_id}/events",
    response_model=ApplicationEventRead,
    status_code=status.HTTP_201_CREATED,
)
def add_application_event(
    application_id: UUID, payload: ApplicationEventCreate, db: Session = Depends(get_db)
) -> ApplicationEventRead:
    return _event_read(service.add_event(db, application_id, payload))


@router.post("/applications/{application_id}/follow-up", response_model=ApplicationRead)
def schedule_follow_up(
    application_id: UUID, payload: FollowUpRequest, db: Session = Depends(get_db)
) -> ApplicationRead:
    application = service.schedule_follow_up(db, application_id, payload)
    job = service.get_job_for_application(db, application)
    return _application_read(application, job)


@router.post(
    "/applications/{application_id}/interview-prep",
    response_model=InterviewPrepAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def queue_interview_prep(
    application_id: UUID, db: Session = Depends(get_db)
) -> InterviewPrepAccepted:
    run, created = service.queue_interview_prep(db, application_id)
    if created:
        enqueue_interview_prep(run.id)
    return InterviewPrepAccepted(
        run_id=run.id,
        application_id=run.application_id,
        job_id=run.job_id,
        status=run.status,
        submitted_externally=False,
        knows_interviewer_questions=False,
    )


@router.get("/applications/{application_id}/interview-prep", response_model=InterviewPrepRunRead)
def get_application_interview_prep(
    application_id: UUID, db: Session = Depends(get_db)
) -> InterviewPrepRunRead:
    run = service.get_latest_interview_prep(db, application_id)
    return InterviewPrepRunRead.model_validate(run)
