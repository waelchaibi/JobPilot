from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.modules.matching import service
from app.modules.matching.schemas import (
    MatchCollectionPage,
    MatchHistoryPage,
    MatchRead,
    MatchRecalculateRequest,
    MatchRunAccepted,
    MatchRunRead,
    MatchSettingsRead,
    MatchSettingsWrite,
)

router = APIRouter()


@router.get("/matches/settings", response_model=MatchSettingsRead)
def get_match_settings(db: Session = Depends(get_db)) -> MatchSettingsRead:
    return MatchSettingsRead.model_validate(service.get_settings(db))


@router.put("/matches/settings", response_model=MatchSettingsRead)
def put_match_settings(
    payload: MatchSettingsWrite, db: Session = Depends(get_db)
) -> MatchSettingsRead:
    return MatchSettingsRead.model_validate(service.update_settings(db, payload.weights))


@router.post(
    "/matches/recalculate",
    response_model=MatchRunAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def recalculate_matches(
    background_tasks: BackgroundTasks,
    payload: MatchRecalculateRequest | None = None,
    db: Session = Depends(get_db),
) -> MatchRunAccepted:
    job_id = payload.job_id if payload is not None else None
    run, created = service.queue_recalculation(db, job_id)
    if created:
        background_tasks.add_task(service.execute_match_run, run.id)
    return MatchRunAccepted(
        run_id=run.id,
        job_id=run.job_id,
        status=run.status,
        scoring_version=run.scoring_version,
    )


@router.get("/matches/runs/{run_id}", response_model=MatchRunRead)
def get_match_run(run_id: UUID, db: Session = Depends(get_db)) -> MatchRunRead:
    return MatchRunRead.model_validate(service.get_match_run(db, run_id))


@router.get("/matches", response_model=MatchCollectionPage)
def list_matches(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    minimum_score: float | None = Query(default=None, ge=0, le=100),
    sort: str = Query(default="overall_score"),
    order: str = Query(default="desc"),
    db: Session = Depends(get_db),
) -> MatchCollectionPage:
    items, total = service.list_matches(
        db,
        skip=skip,
        limit=limit,
        status=status_filter,
        minimum_score=minimum_score,
        sort=sort,
        order=order,
    )
    return MatchCollectionPage(
        items=[service.serialize_match(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/jobs/{job_id}/matches", response_model=MatchHistoryPage)
def list_job_matches(job_id: UUID, db: Session = Depends(get_db)) -> MatchHistoryPage:
    items = service.list_job_match_history(db, job_id)
    return MatchHistoryPage(
        items=[service.serialize_match(item) for item in items],
        total=len(items),
        job_id=job_id,
    )


@router.get("/matches/{match_id}", response_model=MatchRead)
def get_match(match_id: UUID, db: Session = Depends(get_db)) -> MatchRead:
    return service.serialize_match(service.get_match(db, match_id))
