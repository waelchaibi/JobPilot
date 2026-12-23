from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.modules.search import service
from app.modules.search.schemas import (
    MarketReportRead,
    NotificationPreferencePatch,
    NotificationPreferenceRead,
    SavedSearchCollection,
    SavedSearchPatch,
    SavedSearchRead,
    SearchAccepted,
    SearchQuery,
    SearchResultCollection,
    SearchResultItem,
    SearchRunCollection,
    SearchRunRead,
)
from app.workers.enqueue import enqueue_search

router = APIRouter()


@router.post("/searches", response_model=SearchAccepted, status_code=status.HTTP_202_ACCEPTED)
def create_search(payload: SearchQuery, db: Session = Depends(get_db)) -> SearchAccepted:
    run = service.queue_search(db, payload, trigger_type="manual")
    task_id = enqueue_search(run.id)
    run.celery_task_id = task_id
    db.commit()
    db.refresh(run)
    return SearchAccepted(
        run_id=run.id,
        status=run.status,
        stage=run.stage,
        saved_search_id=run.saved_search_id,
        task_id=task_id,
    )


@router.get("/searches", response_model=SearchRunCollection)
def list_searches(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> SearchRunCollection:
    items, total = service.list_search_runs(db, skip=skip, limit=limit)
    return SearchRunCollection(
        items=[SearchRunRead.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/searches/saved", response_model=SavedSearchCollection)
def list_saved_searches(db: Session = Depends(get_db)) -> SavedSearchCollection:
    items = service.list_saved_searches(db)
    return SavedSearchCollection(
        items=[SavedSearchRead.model_validate(item) for item in items],
        total=len(items),
    )


@router.patch("/searches/saved/{saved_search_id}", response_model=SavedSearchRead)
def patch_saved_search(
    saved_search_id: UUID, payload: SavedSearchPatch, db: Session = Depends(get_db)
) -> SavedSearchRead:
    return SavedSearchRead.model_validate(service.patch_saved_search(db, saved_search_id, payload))


@router.post(
    "/searches/saved/{saved_search_id}/run",
    response_model=SearchAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def run_saved_search(saved_search_id: UUID, db: Session = Depends(get_db)) -> SearchAccepted:
    run = service.queue_saved_search_run(db, saved_search_id, trigger_type="manual")
    return SearchAccepted(
        run_id=run.id,
        status=run.status,
        stage=run.stage,
        saved_search_id=run.saved_search_id,
        task_id=run.celery_task_id,
    )


@router.get("/searches/notification-preferences", response_model=NotificationPreferenceRead)
def get_notification_preferences(db: Session = Depends(get_db)) -> NotificationPreferenceRead:
    return NotificationPreferenceRead.model_validate(
        service.get_or_create_notification_preferences(db)
    )


@router.patch("/searches/notification-preferences", response_model=NotificationPreferenceRead)
def patch_notification_preferences(
    payload: NotificationPreferencePatch, db: Session = Depends(get_db)
) -> NotificationPreferenceRead:
    return NotificationPreferenceRead.model_validate(
        service.patch_notification_preferences(db, payload)
    )


@router.get("/searches/{run_id}", response_model=SearchRunRead)
def get_search(run_id: UUID, db: Session = Depends(get_db)) -> SearchRunRead:
    return SearchRunRead.model_validate(service.get_search_run(db, run_id))


@router.get("/searches/{run_id}/results", response_model=SearchResultCollection)
def get_search_results(run_id: UUID, db: Session = Depends(get_db)) -> SearchResultCollection:
    items = service.list_search_results(db, run_id)
    return SearchResultCollection(
        items=[SearchResultItem.model_validate(item) for item in items],
        total=len(items),
        run_id=run_id,
        score_disclaimer=(
            "This score is a prioritization aid for ranking opportunities. "
            "It is not a probability of interview, hiring, or success."
        ),
        score_is_hiring_probability=False,
    )


@router.get("/searches/{run_id}/market-report", response_model=MarketReportRead)
def get_market_report(run_id: UUID, db: Session = Depends(get_db)) -> MarketReportRead:
    report = service.get_market_report(db, run_id)
    return MarketReportRead(
        id=report.id,
        search_run_id=report.search_run_id,
        payload=report.payload,
        created_at=report.created_at,
    )
