"""Asynchronous search orchestration with isolated source errors and visible progress."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.prompts.loader import EXTRACT_JOB_PROMPT_VERSION
from app.config import get_settings
from app.core.db import SessionLocal
from app.modules.jobs.analysis import (
    _latest_successful_run,
    execute_extraction_run,
    get_current_requirements,
    queue_job_analysis,
)
from app.modules.jobs.models import Job
from app.modules.matching.engine import SCORE_DISCLAIMER
from app.modules.matching.models import JobMatch
from app.modules.matching.service import match_job_now
from app.modules.notifications.models import Notification
from app.modules.search.dedup import consolidate_jobs
from app.modules.search.discovery import supplement_matching_jobs_from_database
from app.modules.search.filters import job_matches_query, summarize_query_exclusions
from app.modules.search.market import build_market_report
from app.modules.search.models import (
    MarketReport,
    NotificationPreference,
    SavedSearch,
    SearchRun,
    SearchRunJob,
    SearchRunSource,
)
from app.modules.search.normalize import normalize_listing
from app.modules.search.ranking import (
    adjust_recommendation,
    compatibility_score,
    junior_priority,
    sort_key,
)
from app.modules.sources.discovery import _min_interval, queue_source_fetch
from app.modules.sources.ingest import ingest_listing
from app.modules.sources.models import JobSource, SourceFetchRun
from app.modules.sources.protocol import ConnectorError, ConnectorFetchResult
from app.modules.sources.registry import get_connector
from app.modules.sources.service import ensure_default_sources

logger = logging.getLogger(__name__)

TERMINAL_STATUSES = {"succeeded", "failed", "partial"}
SAFE_ERROR_LIMIT = 300
PROGRESS_STAGES = (
    "started",
    "sources_queried",
    "discovered",
    "normalized",
    "duplicates_removed",
    "analyzed",
    "scored",
    "completed",
    "partial",
)


def _now() -> datetime:
    return datetime.now(UTC)


def _safe_error(message: str) -> str:
    return " ".join(message.split())[:SAFE_ERROR_LIMIT]


def _set_progress(db: Session, run: SearchRun, stage: str, **extra: Any) -> None:
    progress = dict(run.progress or {})
    progress["stage"] = stage
    progress["updated_at"] = _now().isoformat()
    progress.update(extra)
    run.stage = stage
    run.progress = progress
    db.commit()


def _connector_key(source: JobSource) -> str | None:
    key = source.configuration.get("connector") if source.configuration else None
    return str(key) if key else None


def _within_rate_limit(source: JobSource) -> bool:
    interval = _min_interval(source)
    if interval is None or source.last_success_at is None:
        return False
    last_success = source.last_success_at
    if last_success.tzinfo is None:
        last_success = last_success.replace(tzinfo=UTC)
    return _now() - last_success < interval


def _recent_source_jobs(db: Session, source: JobSource) -> list[Job]:
    last_success = source.last_success_at or _now()
    if last_success.tzinfo is None:
        last_success = last_success.replace(tzinfo=UTC)
    cutoff = last_success - timedelta(minutes=15)
    return list(
        db.scalars(select(Job).where(Job.source_id == source.id, Job.last_seen_at >= cutoff))
    )


def _fetch_configuration(source: JobSource, query: dict[str, Any]) -> dict[str, Any]:
    configuration = dict(source.configuration or {})
    configuration["search"] = query
    if query.get("radius_km") is not None:
        configuration["radius_km"] = query.get("radius_km")
    return configuration


def _fetch_one(
    source_id: UUID, query: dict[str, Any]
) -> tuple[UUID, ConnectorFetchResult | None, str | None, str | None]:
    db = SessionLocal()
    try:
        source = db.get(JobSource, source_id)
        if source is None:
            return source_id, None, "SOURCE_NOT_FOUND", "The requested job source does not exist."
        connector_key = _connector_key(source)
        connector = get_connector(connector_key) if connector_key else None
        if connector is None:
            return source_id, None, "UNAVAILABLE", "No connector is registered for this source."
        try:
            result = connector.fetch_jobs(_fetch_configuration(source, query))
            return source_id, result, None, None
        except ConnectorError as exc:
            return source_id, None, exc.code, exc.message
        except Exception:
            logger.exception("Search fetch failed for source %s", source_id)
            return source_id, None, "CONNECTOR_FAILED", "The connector failed."
    finally:
        db.close()


def fail_interrupted_search_run(run_id: UUID, summary: str) -> None:
    """Mark a search failed when the worker stops before the run can finish."""
    db = SessionLocal()
    try:
        run = db.get(SearchRun, run_id)
        if run is None or run.status in TERMINAL_STATUSES:
            return
        run.status = "failed"
        run.stage = "partial"
        run.error_code = "SEARCH_INTERRUPTED"
        run.error_summary = _safe_error(summary)
        run.completed_at = _now()
        db.commit()
    finally:
        db.close()


def execute_search_run(run_id: UUID) -> SearchRun | None:
    db = SessionLocal()
    try:
        run = db.scalar(
            select(SearchRun)
            .options(selectinload(SearchRun.sources), selectinload(SearchRun.jobs))
            .where(SearchRun.id == run_id)
        )
        if run is None:
            logger.warning("Search run %s disappeared before execution", run_id)
            return None
        if run.status in TERMINAL_STATUSES:
            return run

        run.status = "running"
        run.started_at = _now()
        db.commit()
        _set_progress(db, run, "started", sources=[])

        ensure_default_sources(db)
        query = dict(run.query or {})
        sources = [
            source
            for source in db.scalars(select(JobSource).where(JobSource.enabled.is_(True)))
            if _connector_key(source)
        ]
        source_rows: dict[UUID, SearchRunSource] = {}
        for source in sources:
            row = SearchRunSource(
                search_run_id=run.id,
                source_id=source.id,
                status="queued",
                attribution=(source.configuration or {}).get("attribution") or source.name,
            )
            row.started_at = _now()
            db.add(row)
            db.flush()
            source_rows[source.id] = row
        db.commit()

        settings = get_settings()
        fetch_sources = [source for source in sources if not _within_rate_limit(source)]
        workers = max(1, min(settings.search_source_concurrency, max(1, len(fetch_sources))))
        fetch_results: dict[UUID, tuple[ConnectorFetchResult | None, str | None, str | None]] = {}
        if fetch_sources:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {
                    pool.submit(_fetch_one, source.id, query): source.id for source in fetch_sources
                }
                for future in as_completed(futures):
                    source_id, result, error_code, error_summary = future.result()
                    fetch_results[source_id] = (result, error_code, error_summary)

        discovered = 0
        created = 0
        updated = 0
        failed_sources = 0
        succeeded_sources = 0
        reused_sources = 0
        ingested_job_ids: list[UUID] = []

        for source in sources:
            row = source_rows[source.id]
            row.started_at = row.started_at or _now()
            row.status = "running"
            result, error_code, error_summary = fetch_results.get(
                source.id, (None, "CONNECTOR_FAILED", "The connector did not return a result.")
            )
            fetch_run = queue_source_fetch(db, source, trigger_type="search")
            fetch_run = db.get(SourceFetchRun, fetch_run.id) or fetch_run
            fetch_run.status = "running"
            fetch_run.started_at = _now()
            db.commit()

            if _within_rate_limit(source):
                reused = _recent_source_jobs(db, source)
                for job in reused:
                    discovered += 1
                    if job.id not in ingested_job_ids:
                        ingested_job_ids.append(job.id)
                row.status = "reused"
                row.fetched_count = 0
                row.kept_count = len(reused)
                row.error_code = "RATE_LIMITED"
                if reused:
                    row.error_summary = (
                        "Reused listings from the last successful fetch because the "
                        "source rate limit has not elapsed."
                    )
                else:
                    row.error_summary = (
                        "Rate limited; no listings were available to reuse from the "
                        "last successful fetch (0 stored)."
                    )
                row.completed_at = _now()
                fetch_run.status = "skipped"
                fetch_run.error_code = "RATE_LIMITED"
                fetch_run.error_summary = row.error_summary
                fetch_run.skipped_count = len(reused)
                fetch_run.completed_at = _now()
                reused_sources += 1
                db.commit()
                continue

            if error_code:
                unavailable = error_code in {"UNAVAILABLE", "CONNECTOR_NOT_FOUND"}
                status = "unavailable" if unavailable else "failed"
                row.status = status
                row.error_code = error_code
                row.error_summary = _safe_error(error_summary or "The source could not be queried.")
                row.completed_at = _now()
                fetch_run.status = "failed" if status == "failed" else "skipped"
                fetch_run.error_code = error_code
                fetch_run.error_summary = row.error_summary
                fetch_run.completed_at = _now()
                failed_sources += 1
                db.commit()
                continue

            assert result is not None
            kept = 0
            source_created = 0
            source_updated = 0
            skipped = 0
            for listing in result.listings:
                discovered += 1
                try:
                    outcome = ingest_listing(db, source, listing)
                except Exception:
                    logger.exception(
                        "Skipped a listing that could not be ingested from %s", source.id
                    )
                    db.rollback()
                    source = db.get(JobSource, source.id) or source
                    fetch_run = db.get(SourceFetchRun, fetch_run.id) or fetch_run
                    row = db.get(SearchRunSource, row.id) or row
                    skipped += 1
                    continue
                if outcome == "created":
                    created += 1
                    source_created += 1
                    kept += 1
                elif outcome == "updated":
                    updated += 1
                    source_updated += 1
                    kept += 1
                else:
                    skipped += 1
                listing = normalize_listing(listing)
                job = None
                if listing.external_id:
                    job = db.scalar(
                        select(Job).where(
                            Job.source_id == source.id, Job.external_id == listing.external_id
                        )
                    )
                if job is None and listing.url:
                    from app.modules.jobs.canonicalize import canonicalize_url

                    try:
                        canonical = canonicalize_url(listing.url)
                    except ValueError:
                        canonical = None
                    if canonical:
                        job = db.scalar(select(Job).where(Job.canonical_url == canonical))
                if job is None:
                    from app.modules.search.dedup import find_cross_source_duplicate

                    job = find_cross_source_duplicate(db, listing)
                if job is not None and job.id not in ingested_job_ids:
                    ingested_job_ids.append(job.id)

            row.status = "succeeded"
            row.fetched_count = len(result.listings)
            row.kept_count = kept
            summaries: list[str] = []
            if result.errors:
                summaries.extend(result.errors)
            if result.filter_stats:
                stats = ", ".join(
                    f"{key}={value}" for key, value in sorted(result.filter_stats.items())
                )
                summaries.append(f"Connector filter stats: {stats}")
            row.error_summary = _safe_error("; ".join(summaries)) if summaries else None
            row.completed_at = _now()
            fetch_run.fetched_count = len(result.listings)
            fetch_run.created_count = source_created
            fetch_run.updated_count = source_updated
            fetch_run.skipped_count = skipped + len(result.errors)
            fetch_run.status = "succeeded"
            fetch_run.completed_at = _now()
            source.last_success_at = fetch_run.completed_at
            succeeded_sources += 1
            db.commit()

        supplement_result = supplement_matching_jobs_from_database(
            db, query=query, ingested_job_ids=ingested_job_ids
        )
        supplemented = supplement_result.count
        supplemented_job_ids = list(supplement_result.job_ids)
        if supplemented:
            discovered += supplemented

        run = db.get(SearchRun, run_id)
        if run is None:
            return None
        run.discovered_count = discovered
        db.commit()
        _set_progress(
            db,
            run,
            "sources_queried",
            succeeded=succeeded_sources,
            reused=reused_sources,
            failed=failed_sources,
            supplemented_from_database=supplemented,
            supplemented_job_ids=supplemented_job_ids,
        )
        _set_progress(db, run, "discovered", discovered_count=discovered)

        jobs = [db.get(Job, job_id) for job_id in ingested_job_ids]
        jobs = [job for job in jobs if job is not None]
        run.normalized_count = len(jobs)
        db.commit()
        _set_progress(db, run, "normalized", normalized_count=len(jobs))

        jobs = consolidate_jobs(db, jobs)
        unique_ids = [job.id for job in jobs]
        duplicate_count = max(0, discovered - len(unique_ids))
        run.duplicate_count = duplicate_count
        db.commit()
        candidate_jobs = [db.get(Job, job_id) for job_id in unique_ids]
        candidate_jobs = [job for job in candidate_jobs if job is not None]
        exclusion_summary = summarize_query_exclusions(candidate_jobs, query)
        matched_jobs = [job for job in candidate_jobs if job_matches_query(job, query)]
        _set_progress(
            db,
            run,
            "duplicates_removed",
            duplicate_count=duplicate_count,
            query_exclusions=exclusion_summary,
            unique_listings=len(candidate_jobs),
            matched_after_filter=len(matched_jobs),
            supplemented_job_ids=supplemented_job_ids,
        )

        analyzed = 0
        max_analyze = settings.search_max_jobs_to_analyze
        for job in matched_jobs[:max_analyze]:
            latest = _latest_successful_run(db, job.id)
            if (
                latest is not None
                and latest.input_content_hash == job.description_hash
                and latest.prompt_version == EXTRACT_JOB_PROMPT_VERSION
            ):
                analyzed += 1
                continue
            extraction, should_enqueue = queue_job_analysis(db, job.id)
            if should_enqueue or extraction.status not in {"succeeded"}:
                execute_extraction_run(extraction.id)
            analyzed += 1
        run = db.get(SearchRun, run_id)
        if run is None:
            return None
        run.analyzed_count = analyzed
        db.commit()
        _set_progress(db, run, "analyzed", analyzed_count=analyzed)

        scored_rows: list[tuple[Job, JobMatch | None, float | None]] = []
        for job in matched_jobs[:max_analyze]:
            try:
                match = match_job_now(db, job.id, trigger_type="search", search_context=query)
            except Exception:
                logger.exception("Matching failed for job %s during search %s", job.id, run_id)
                match = None
            if match is not None:
                breakdown = match.score_breakdown or {}
                adjusted = adjust_recommendation(
                    match.recommendation,
                    job,
                    query,
                    overall_score=match.overall_score,
                    compatibility_status=(
                        "insufficient_evidence"
                        if breakdown.get("technical_skills") is None
                        else "scored"
                    ),
                    seniority_score=breakdown.get("seniority_alignment"),
                    missing_required_skills=list(match.missing_required_skills or []),
                    technical_score=breakdown.get("technical_skills"),
                )
                if adjusted != match.recommendation:
                    match.recommendation = adjusted
                    db.commit()
            _run, requirements = get_current_requirements(db, job.id)
            scored_rows.append((job, match, compatibility_score(match, requirements)))
        run = db.get(SearchRun, run_id)
        if run is None:
            return None
        run.scored_count = len([item for item in scored_rows if item[1] is not None])
        db.commit()
        _set_progress(db, run, "scored", scored_count=run.scored_count)

        scored_rows.sort(key=lambda item: sort_key(item[0], item[2], query))
        for index, (job, match, score) in enumerate(scored_rows, start=1):
            db.add(
                SearchRunJob(
                    search_run_id=run.id,
                    job_id=job.id,
                    match_id=match.id if match is not None else None,
                    rank=index,
                    junior_priority=junior_priority(job, query),
                    overall_score=score,
                )
            )
        run.result_count = len(scored_rows)
        db.commit()

        source_payload = []
        source_rows_query = select(SearchRunSource).where(SearchRunSource.search_run_id == run.id)
        for row in db.scalars(source_rows_query):
            source = db.get(JobSource, row.source_id)
            source_payload.append(
                {
                    "source_id": str(row.source_id),
                    "name": source.name if source else None,
                    "status": row.status,
                    "fetched_count": row.fetched_count,
                    "kept_count": row.kept_count,
                    "attribution": row.attribution,
                    "error_code": row.error_code,
                    "error_summary": row.error_summary,
                    "completed_at": row.completed_at.isoformat() if row.completed_at else None,
                    "status_kind": (
                        "reused"
                        if row.status == "reused" or row.error_code == "RATE_LIMITED"
                        else row.status
                    ),
                }
            )
        report_jobs = [item[0] for item in scored_rows]
        payload = build_market_report(
            db,
            query=query,
            jobs=report_jobs,
            source_rows=source_payload,
            discovered_count=discovered,
            duplicate_count=duplicate_count,
            analyzed_count=analyzed,
        )
        db.add(MarketReport(search_run_id=run.id, payload=payload))

        partial = failed_sources > 0 and (succeeded_sources + reused_sources) > 0
        if succeeded_sources == 0 and reused_sources == 0 and sources:
            run.status = "failed"
            run.stage = "partial"
            run.error_code = "ALL_SOURCES_FAILED"
            run.error_summary = "Every enabled source failed or was unavailable."
        elif partial:
            run.status = "partial"
            run.stage = "partial"
        else:
            run.status = "succeeded"
            run.stage = "completed"
        run.completed_at = _now()
        db.commit()
        _set_progress(
            db,
            run,
            run.stage,
            result_count=run.result_count,
            score_disclaimer=SCORE_DISCLAIMER,
        )

        if run.saved_search_id:
            saved = db.get(SavedSearch, run.saved_search_id)
            if saved is not None:
                saved.last_run_at = run.completed_at
                saved.updated_at = _now()
                db.commit()

        prefs = db.scalar(select(NotificationPreference).limit(1))
        notify = True
        if prefs is not None:
            notify = (
                prefs.in_app_on_recurring_search
                if run.trigger_type == "scheduled"
                else prefs.in_app_on_search_complete
            )
        if notify:
            db.add(
                Notification(
                    notification_type="search_complete",
                    title="Search finished",
                    message=(
                        f"{run.result_count} listings ranked for {query.get('role')}. "
                        "Scores are not hiring probabilities."
                    ),
                    related_entity_type="search_run",
                    related_entity_id=run.id,
                    dedupe_key=f"search-complete:{run.id}",
                )
            )
            db.commit()
        logger.info(
            "Search run %s finished status=%s results=%s",
            run.id,
            run.status,
            run.result_count,
        )
        return run
    except Exception:
        db.rollback()
        run = db.get(SearchRun, run_id)
        if run is not None and run.status not in TERMINAL_STATUSES:
            run.status = "failed"
            run.stage = "partial"
            run.error_code = "SEARCH_FAILED"
            run.error_summary = "The search run failed."
            run.completed_at = _now()
            db.commit()
        logger.exception("Search run %s failed unexpectedly", run_id)
        return run
    finally:
        db.close()


def run_due_saved_searches() -> dict[str, int]:
    db = SessionLocal()
    started = 0
    try:
        now = _now()
        searches = list(
            db.scalars(
                select(SavedSearch).where(
                    SavedSearch.enabled.is_(True),
                    SavedSearch.cadence.in_(("daily", "weekly")),
                )
            )
        )
        from datetime import timedelta

        due_ids: list[UUID] = []
        for saved in searches:
            delta = timedelta(days=1 if saved.cadence == "daily" else 7)
            if saved.last_run_at is None or now - saved.last_run_at >= delta:
                due_ids.append(saved.id)
        db.close()
        db = None
        from app.modules.search.service import queue_saved_search_run

        for saved_id in due_ids:
            inner = SessionLocal()
            try:
                queue_saved_search_run(inner, saved_id, trigger_type="scheduled")
                started += 1
            finally:
                inner.close()
        return {"started": started}
    finally:
        if db is not None:
            db.close()
