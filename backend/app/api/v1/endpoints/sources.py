from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.modules.sources import service
from app.modules.sources.schemas import (
    DiscoveryAccepted,
    JobSourceCollection,
    JobSourcePatch,
    JobSourceRead,
    SourceFetchRunCollection,
    SourceFetchRunRead,
)
from app.workers.enqueue import enqueue_discovery

router = APIRouter()


@router.get("/sources", response_model=JobSourceCollection)
def list_sources(db: Session = Depends(get_db)) -> JobSourceCollection:
    items = service.list_sources(db)
    return JobSourceCollection(
        items=[JobSourceRead.model_validate(item) for item in items],
        total=len(items),
    )


@router.post(
    "/sources/discover",
    response_model=DiscoveryAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def discover_sources(db: Session = Depends(get_db)) -> DiscoveryAccepted:
    sources = [item for item in service.list_sources(db) if item.enabled]
    task_id = enqueue_discovery("manual")
    return DiscoveryAccepted(
        status="queued",
        trigger_type="manual",
        task_id=task_id,
        source_ids=[item.id for item in sources],
    )


@router.get("/sources/fetch-runs", response_model=SourceFetchRunCollection)
def list_fetch_runs(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    source_id: UUID | None = None,
    db: Session = Depends(get_db),
) -> SourceFetchRunCollection:
    items, total = service.list_fetch_runs(db, source_id=source_id, skip=skip, limit=limit)
    return SourceFetchRunCollection(
        items=[SourceFetchRunRead.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/sources/fetch-runs/{run_id}", response_model=SourceFetchRunRead)
def get_fetch_run(run_id: UUID, db: Session = Depends(get_db)) -> SourceFetchRunRead:
    return SourceFetchRunRead.model_validate(service.get_fetch_run(db, run_id))


@router.get("/sources/{source_id}", response_model=JobSourceRead)
def get_source(source_id: UUID, db: Session = Depends(get_db)) -> JobSourceRead:
    return JobSourceRead.model_validate(service.get_source(db, source_id))


@router.patch("/sources/{source_id}", response_model=JobSourceRead)
def patch_source(
    source_id: UUID, payload: JobSourcePatch, db: Session = Depends(get_db)
) -> JobSourceRead:
    return JobSourceRead.model_validate(service.patch_source(db, source_id, payload))


@router.get("/sources/{source_id}/fetch-runs", response_model=SourceFetchRunCollection)
def list_source_fetch_runs(
    source_id: UUID,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> SourceFetchRunCollection:
    items, total = service.list_fetch_runs(db, source_id=source_id, skip=skip, limit=limit)
    return SourceFetchRunCollection(
        items=[SourceFetchRunRead.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )
