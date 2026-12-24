from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError
from app.modules.jobs.models import Job, JobProvenance
from app.modules.matching.engine import SCORE_DISCLAIMER
from app.modules.matching.models import JobMatch
from app.modules.search.models import (
    MarketReport,
    NotificationPreference,
    SavedSearch,
    SearchRun,
    SearchRunJob,
)
from app.modules.search.schemas import (
    NotificationPreferencePatch,
    SavedSearchPatch,
    SearchQuery,
)
from app.modules.sources.models import JobSource


def _now() -> datetime:
    return datetime.now(UTC)


def _run_query():
    return select(SearchRun).options(selectinload(SearchRun.sources))


def get_search_run(db: Session, run_id: UUID) -> SearchRun:
    run = db.scalar(_run_query().where(SearchRun.id == run_id))
    if run is None:
        raise AppError(404, "SEARCH_RUN_NOT_FOUND", "The requested search run does not exist.")
    return run


def list_search_runs(db: Session, *, skip: int, limit: int) -> tuple[list[SearchRun], int]:
    total = int(db.scalar(select(func.count()).select_from(SearchRun)) or 0)
    items = list(
        db.scalars(
            _run_query()
            .order_by(SearchRun.created_at.desc(), SearchRun.id.desc())
            .offset(skip)
            .limit(limit)
        )
    )
    return items, total


def _save_search(db: Session, payload: SearchQuery) -> SavedSearch | None:
    if not payload.save:
        return None
    name = payload.name or f"{payload.role} · {', '.join(payload.locations)}"
    saved = SavedSearch(
        name=name,
        query=payload.stored_query(),
        cadence=payload.cadence,
        enabled=True,
        notify_in_app=True,
    )
    db.add(saved)
    db.commit()
    db.refresh(saved)
    return saved


def queue_search(
    db: Session,
    payload: SearchQuery,
    *,
    trigger_type: str = "manual",
    saved_search_id: UUID | None = None,
) -> SearchRun:
    saved = None
    if saved_search_id is not None:
        saved = db.get(SavedSearch, saved_search_id)
        if saved is None:
            raise AppError(
                404, "SAVED_SEARCH_NOT_FOUND", "The requested saved search does not exist."
            )
    elif payload.save:
        saved = _save_search(db, payload)
    run = SearchRun(
        saved_search_id=saved.id if saved is not None else saved_search_id,
        status="queued",
        stage="started",
        trigger_type=trigger_type,
        query=payload.stored_query() if saved is None else dict(saved.query),
        progress={"stage": "started"},
    )
    if saved is not None and saved_search_id is not None:
        run.query = dict(saved.query)
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def queue_saved_search_run(
    db: Session, saved_search_id: UUID, trigger_type: str = "manual"
) -> SearchRun:
    saved = db.get(SavedSearch, saved_search_id)
    if saved is None:
        raise AppError(404, "SAVED_SEARCH_NOT_FOUND", "The requested saved search does not exist.")
    run = SearchRun(
        saved_search_id=saved.id,
        status="queued",
        stage="started",
        trigger_type=trigger_type,
        query=dict(saved.query),
        progress={"stage": "started"},
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    from app.workers.enqueue import enqueue_search

    task_id = enqueue_search(run.id)
    run.celery_task_id = task_id
    db.commit()
    db.refresh(run)
    return run


def list_saved_searches(db: Session) -> list[SavedSearch]:
    return list(db.scalars(select(SavedSearch).order_by(SavedSearch.created_at.desc())))


def patch_saved_search(
    db: Session, saved_search_id: UUID, payload: SavedSearchPatch
) -> SavedSearch:
    saved = db.get(SavedSearch, saved_search_id)
    if saved is None:
        raise AppError(404, "SAVED_SEARCH_NOT_FOUND", "The requested saved search does not exist.")
    data = payload.model_dump(exclude_unset=True)
    if "query" in data and payload.query is not None:
        saved.query = payload.query.stored_query()
        data.pop("query")
    for key, value in data.items():
        setattr(saved, key, value)
    saved.updated_at = _now()
    db.commit()
    db.refresh(saved)
    return saved


def list_search_results(db: Session, run_id: UUID) -> list[dict]:
    run = get_search_run(db, run_id)
    rows = list(
        db.scalars(
            select(SearchRunJob)
            .where(SearchRunJob.search_run_id == run.id)
            .order_by(SearchRunJob.rank.asc())
        )
    )
    progress = dict(run.progress or {})
    supplemented_ids = {str(item) for item in (progress.get("supplemented_job_ids") or [])}
    items = []
    for row in rows:
        job = db.get(Job, row.job_id)
        if job is None:
            continue
        match = db.get(JobMatch, row.match_id) if row.match_id else None
        source = db.get(JobSource, job.source_id) if job.source_id else None
        provenance = list(db.scalars(select(JobProvenance).where(JobProvenance.job_id == job.id)))
        attribution = []
        source_urls = []
        for item in provenance:
            label = item.attribution or (source.name if source else None)
            if label and label not in attribution:
                attribution.append(label)
            if item.url and item.url not in source_urls:
                source_urls.append(item.url)
        if job.canonical_url and job.canonical_url not in source_urls:
            source_urls.append(job.canonical_url)
        items.append(
            {
                "job_id": job.id,
                "discovery_origin": (
                    "previously_stored"
                    if str(job.id) in supplemented_ids
                    else "fresh_fetch"
                ),
                "match_id": match.id if match else None,
                "rank": row.rank,
                "junior_priority": row.junior_priority,
                "overall_score": row.overall_score,
                "technical_skills_compared": bool(
                    match and (match.score_breakdown or {}).get("technical_skills") is not None
                ),
                "compatibility_status": (
                    "scored"
                    if match
                    and (match.score_breakdown or {}).get("technical_skills") is not None
                    and row.overall_score is not None
                    else "insufficient_evidence"
                ),
                "coverage": match.coverage if match else None,
                "title": job.title,
                "company_name": job.company_name,
                "location_text": job.location_text,
                "country": job.country,
                "seniority": job.seniority,
                "work_arrangement": job.work_arrangement,
                "canonical_url": job.canonical_url,
                "source_urls": source_urls,
                "source_name": source.name if source else None,
                "attribution": attribution,
                "score_disclaimer": SCORE_DISCLAIMER,
                "score_is_hiring_probability": False,
                "strengths": list(match.strengths or []) if match else [],
                "gaps": list(match.gaps or []) if match else [],
                "unknowns": list(match.unknowns or []) if match else [],
                "recommendation": (
                    "insufficient_evidence"
                    if match
                    and (
                        (match.score_breakdown or {}).get("technical_skills") is None
                        or row.overall_score is None
                    )
                    else (match.recommendation if match else None)
                ),
            }
        )
    return items


def get_market_report(db: Session, run_id: UUID) -> MarketReport:
    get_search_run(db, run_id)
    report = db.scalar(select(MarketReport).where(MarketReport.search_run_id == run_id))
    if report is None:
        raise AppError(404, "MARKET_REPORT_NOT_FOUND", "The market report is not ready yet.")
    return report


def get_or_create_notification_preferences(db: Session) -> NotificationPreference:
    prefs = db.scalar(select(NotificationPreference).limit(1))
    if prefs is not None:
        return prefs
    prefs = NotificationPreference(
        in_app_on_search_complete=True,
        in_app_on_recurring_search=True,
    )
    db.add(prefs)
    db.commit()
    db.refresh(prefs)
    return prefs


def patch_notification_preferences(
    db: Session, payload: NotificationPreferencePatch
) -> NotificationPreference:
    prefs = get_or_create_notification_preferences(db)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(prefs, key, value)
    prefs.updated_at = _now()
    db.commit()
    db.refresh(prefs)
    return prefs
