import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.modules.sources.ingest import ingest_listing
from app.modules.sources.models import JobSource, SourceFetchRun
from app.modules.sources.protocol import ConnectorError
from app.modules.sources.registry import get_connector
from app.modules.sources.service import ensure_default_sources

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = {"queued", "running"}
TERMINAL_STATUSES = {"succeeded", "failed", "skipped"}
SAFE_ERROR_LIMIT = 300


def _now() -> datetime:
    return datetime.now(UTC)


def _safe_error(message: str) -> str:
    cleaned = " ".join(message.split())
    return cleaned[:SAFE_ERROR_LIMIT]


def _connector_key(source: JobSource) -> str | None:
    key = source.configuration.get("connector") if source.configuration else None
    return str(key) if key else None


def _min_interval(source: JobSource) -> timedelta | None:
    raw = (source.configuration or {}).get("min_interval_seconds")
    if raw is None:
        return None
    try:
        seconds = int(raw)
    except (TypeError, ValueError):
        return None
    if seconds <= 0:
        return None
    return timedelta(seconds=seconds)


def _active_run(db: Session, source_id: UUID) -> SourceFetchRun | None:
    return db.scalar(
        select(SourceFetchRun)
        .where(SourceFetchRun.source_id == source_id, SourceFetchRun.status.in_(ACTIVE_STATUSES))
        .order_by(SourceFetchRun.created_at.desc())
    )


def queue_source_fetch(
    db: Session,
    source: JobSource,
    *,
    trigger_type: str,
    celery_task_id: str | None = None,
) -> SourceFetchRun:
    active = _active_run(db, source.id)
    if active is not None:
        logger.info("Reusing in-flight fetch run %s for source %s", active.id, source.id)
        return active
    run = SourceFetchRun(
        source_id=source.id,
        status="queued",
        trigger_type=trigger_type,
        celery_task_id=celery_task_id,
        fetched_count=0,
        created_count=0,
        updated_count=0,
        skipped_count=0,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def execute_source_fetch(run_id: UUID) -> SourceFetchRun | None:
    db = SessionLocal()
    try:
        run = db.get(SourceFetchRun, run_id)
        if run is None:
            logger.warning("Source fetch run %s disappeared before execution", run_id)
            return None
        if run.status in TERMINAL_STATUSES:
            return run
        source = db.get(JobSource, run.source_id)
        if source is None:
            run.status = "failed"
            run.error_code = "SOURCE_NOT_FOUND"
            run.error_summary = "The requested job source does not exist."
            run.completed_at = _now()
            db.commit()
            return run

        run.status = "running"
        run.started_at = _now()
        db.commit()

        connector_key = _connector_key(source)
        connector = get_connector(connector_key) if connector_key else None
        if connector is None:
            run.status = "failed"
            run.error_code = "CONNECTOR_NOT_FOUND"
            run.error_summary = "No connector is registered for this source."
            run.completed_at = _now()
            db.commit()
            return run

        try:
            result = connector.fetch_jobs(dict(source.configuration or {}))
        except ConnectorError as exc:
            run = db.get(SourceFetchRun, run_id)
            if run is None:
                return None
            run.status = "failed"
            run.error_code = exc.code
            run.error_summary = _safe_error(exc.message)
            run.completed_at = _now()
            db.commit()
            logger.info("Fetch run %s failed for source %s with %s", run_id, source.id, exc.code)
            return run
        except Exception:
            logger.exception("Fetch run %s failed unexpectedly for source %s", run_id, source.id)
            run = db.get(SourceFetchRun, run_id)
            if run is None:
                return None
            run.status = "failed"
            run.error_code = "CONNECTOR_FAILED"
            run.error_summary = "The connector failed."
            run.completed_at = _now()
            db.commit()
            return run

        if not result.listings and result.errors:
            run.status = "failed"
            run.error_code = "FETCH_FAILED"
            run.error_summary = _safe_error("; ".join(result.errors))
            run.completed_at = _now()
            db.commit()
            return run

        created = updated = skipped = 0
        for listing in result.listings:
            outcome = ingest_listing(db, source, listing)
            if outcome == "created":
                created += 1
            elif outcome == "updated":
                updated += 1
            else:
                skipped += 1

        run = db.get(SourceFetchRun, run_id)
        source = db.get(JobSource, run.source_id) if run is not None else None
        if run is None or source is None:
            return run
        run.fetched_count = len(result.listings)
        run.created_count = created
        run.updated_count = updated
        run.skipped_count = skipped + len(result.errors)
        run.status = "succeeded"
        run.error_code = None
        run.error_summary = _safe_error("; ".join(result.errors)) if result.errors else None
        run.completed_at = _now()
        source.last_success_at = run.completed_at
        source.updated_at = _now()
        db.commit()
        logger.info(
            "Fetch run %s succeeded for source %s created=%s updated=%s",
            run.id,
            source.id,
            created,
            updated,
        )
        return run
    except Exception:
        db.rollback()
        run = db.get(SourceFetchRun, run_id)
        if run is not None and run.status not in TERMINAL_STATUSES:
            run.status = "failed"
            run.error_code = "FETCH_RUN_FAILED"
            run.error_summary = "The source fetch run failed."
            run.completed_at = _now()
            db.commit()
        logger.exception("Source fetch run %s failed unexpectedly", run_id)
        return run
    finally:
        db.close()


def discover_enabled_sources(
    *,
    trigger_type: str = "scheduled",
    celery_task_id: str | None = None,
    respect_interval: bool = True,
) -> list[UUID]:
    db = SessionLocal()
    run_ids: list[UUID] = []
    try:
        ensure_default_sources(db)
        sources = list(
            db.scalars(
                select(JobSource).where(JobSource.enabled.is_(True)).order_by(JobSource.name)
            )
        )
        queued: list[UUID] = []
        now = _now()
        for source in sources:
            if _connector_key(source) is None:
                continue
            interval = _min_interval(source)
            if (
                respect_interval
                and interval is not None
                and source.last_success_at is not None
                and now - source.last_success_at < interval
            ):
                logger.info(
                    "Skipping source %s because its fetch interval has not elapsed",
                    source.id,
                )
                continue
            run = queue_source_fetch(
                db, source, trigger_type=trigger_type, celery_task_id=celery_task_id
            )
            queued.append(run.id)
        db.close()
        db = None
        for run_id in queued:
            try:
                execute_source_fetch(run_id)
            except Exception:
                logger.exception("Discovery isolated a failure for fetch run %s", run_id)
            run_ids.append(run_id)
        return run_ids
    finally:
        if db is not None:
            db.close()
