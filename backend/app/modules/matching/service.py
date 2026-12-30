import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from app.core.db import SessionLocal
from app.core.errors import AppError
from app.modules.jobs.analysis import get_current_requirements
from app.modules.jobs.models import Job
from app.modules.jobs.service import get_job
from app.modules.matching.engine import (
    COMPATIBILITY_INSUFFICIENT,
    COMPATIBILITY_SCORED,
    SCORE_DISCLAIMER,
    SCORING_VERSION,
    score_match,
)
from app.modules.matching.models import JobMatch, MatchRun
from app.modules.matching.schemas import MATCH_SORT_FIELDS, MatchRead, ScoreBreakdown
from app.modules.matching.snapshot import (
    candidate_snapshot,
    job_snapshot,
    job_snapshot_payload,
    profile_snapshot_payload,
    stable_hash,
)
from app.modules.matching.weights import DEFAULT_WEIGHTS, WeightValidationError, normalize_weights
from app.modules.profile.service import get_or_create_profile

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = {"queued", "running"}
TERMINAL_STATUSES = {"succeeded", "failed"}


def _now() -> datetime:
    return datetime.now(UTC)


def _match_query() -> Select[tuple[JobMatch]]:
    return select(JobMatch).options(selectinload(JobMatch.job))


def current_weights(db: Session) -> dict[str, float]:
    profile = get_or_create_profile(db)
    try:
        return normalize_weights(profile.preferences.matching_weights)
    except WeightValidationError:
        logger.warning("Stored matching weights were invalid; using defaults")
        return normalize_weights(None)


def get_settings(db: Session) -> dict:
    return {
        "scoring_version": SCORING_VERSION,
        "weights": current_weights(db),
        "default_weights": dict(DEFAULT_WEIGHTS),
        "score_disclaimer": SCORE_DISCLAIMER,
        "score_is_hiring_probability": False,
        "semantic_matching": (
            "Scoring version 2.0 classifies each requirement as equivalent, strongly "
            "related, partially related, unrelated, or uncertain. Exact names and "
            "aliases are checked first. Different expressions with the same meaning "
            "are compared with a local multilingual embedding model. Related concepts "
            "never receive a full skill match."
        ),
    }


def update_settings(db: Session, weights: dict[str, float]) -> dict:
    profile = get_or_create_profile(db)
    try:
        normalized = normalize_weights(weights)
    except WeightValidationError as exc:
        raise AppError(422, "VALIDATION_ERROR", str(exc)) from exc
    profile.preferences.matching_weights = normalized
    profile.preferences.updated_at = _now()
    profile.updated_at = _now()
    db.commit()
    return get_settings(db)


def get_match_run(db: Session, run_id: UUID) -> MatchRun:
    run = db.get(MatchRun, run_id)
    if run is None:
        raise AppError(404, "MATCH_RUN_NOT_FOUND", "The requested match run does not exist.")
    return run


def queue_recalculation(
    db: Session, job_id: UUID | None = None, trigger_type: str = "manual"
) -> tuple[MatchRun, bool]:
    if job_id is not None:
        get_job(db, job_id)
    active = db.scalar(
        select(MatchRun)
        .where(
            MatchRun.status.in_(ACTIVE_STATUSES),
            MatchRun.job_id == job_id if job_id is not None else MatchRun.job_id.is_(None),
        )
        .order_by(MatchRun.created_at.desc())
    )
    if active is not None:
        logger.info("Reusing in-flight match run %s", active.id)
        return active, False

    run = MatchRun(
        job_id=job_id,
        status="queued",
        trigger_type=trigger_type,
        scoring_version=SCORING_VERSION,
        matches_created=0,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    logger.info("Queued match run %s", run.id)
    return run, True


def _jobs_to_score(db: Session, job_id: UUID | None) -> list[Job]:
    if job_id is not None:
        return [get_job(db, job_id)]
    return list(db.scalars(select(Job).order_by(Job.first_seen_at.asc(), Job.id.asc())))


def persist_match(
    db: Session,
    job: Job,
    *,
    match_run_id: UUID | None = None,
    search_context: dict | None = None,
) -> JobMatch:
    profile = get_or_create_profile(db)
    extraction_run, requirements = get_current_requirements(db, job.id)
    candidate = candidate_snapshot(profile)
    snapshot = job_snapshot(job, requirements, extraction_run)
    weights = current_weights(db)
    result = score_match(candidate, snapshot, weights, search_context=search_context)
    match = JobMatch(
        job_id=job.id,
        candidate_id=profile.id,
        match_run_id=match_run_id,
        overall_score=result.overall_score,
        coverage=result.coverage,
        score_breakdown=result.score_breakdown,
        strengths=result.strengths,
        gaps=result.gaps,
        unknowns=result.unknowns,
        concerns=result.concerns,
        missing_required_skills=result.missing_required_skills,
        missing_preferred_skills=result.missing_preferred_skills,
        requirement_matches=result.requirement_matches,
        evidence_refs=result.evidence_refs,
        recommendation=result.recommendation,
        scoring_version=result.scoring_version,
        profile_snapshot_version=stable_hash(profile_snapshot_payload(profile)),
        job_snapshot_version=stable_hash(job_snapshot_payload(snapshot)),
        weights_snapshot=result.weights,
        score_disclaimer=result.score_disclaimer,
    )
    db.add(match)
    db.commit()
    db.refresh(match)
    logger.info("Stored match %s for job %s", match.id, job.id)
    return get_match(db, match.id)


def execute_match_run(run_id: UUID) -> None:
    db = SessionLocal()
    try:
        run = db.get(MatchRun, run_id)
        if run is None:
            logger.warning("Match run %s disappeared before execution", run_id)
            return
        if run.status in TERMINAL_STATUSES:
            return
        run.status = "running"
        run.started_at = _now()
        db.commit()

        jobs = _jobs_to_score(db, run.job_id)
        created = 0
        for job in jobs:
            persist_match(db, job, match_run_id=run.id)
            created += 1

        run = db.get(MatchRun, run_id)
        if run is None:
            return
        run.status = "succeeded"
        run.matches_created = created
        run.completed_at = _now()
        run.error_code = None
        run.error_summary = None
        db.commit()
        logger.info("Match run %s succeeded with %s matches", run_id, created)
    except Exception:
        db.rollback()
        run = db.get(MatchRun, run_id)
        if run is not None and run.status not in TERMINAL_STATUSES:
            run.status = "failed"
            run.error_code = "MATCH_FAILED"
            run.error_summary = "The match run failed."
            run.completed_at = _now()
            db.commit()
        logger.exception("Match run %s failed unexpectedly", run_id)
    finally:
        db.close()


def match_job_now(
    db: Session,
    job_id: UUID,
    trigger_type: str = "extraction",
    *,
    search_context: dict | None = None,
) -> JobMatch:
    job = get_job(db, job_id)
    run = MatchRun(
        job_id=job.id,
        status="running",
        trigger_type=trigger_type,
        scoring_version=SCORING_VERSION,
        started_at=_now(),
        matches_created=0,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    try:
        match = persist_match(
            db, job, match_run_id=run.id, search_context=search_context
        )
        run = db.get(MatchRun, run.id)
        if run is not None:
            run.status = "succeeded"
            run.matches_created = 1
            run.completed_at = _now()
            db.commit()
        return match
    except Exception:
        db.rollback()
        run = db.get(MatchRun, run.id)
        if run is not None:
            run.status = "failed"
            run.error_code = "MATCH_FAILED"
            run.error_summary = "The match run failed."
            run.completed_at = _now()
            db.commit()
        raise


def latest_match_ids_query(candidate_id: UUID):
    ranked = (
        select(
            JobMatch.id.label("id"),
            func.row_number()
            .over(
                partition_by=JobMatch.job_id,
                order_by=(JobMatch.created_at.desc(), JobMatch.id.desc()),
            )
            .label("rank"),
        )
        .where(JobMatch.candidate_id == candidate_id)
        .subquery()
    )
    return select(ranked.c.id).where(ranked.c.rank == 1)


def latest_matches_by_job(db: Session) -> dict[UUID, JobMatch]:
    profile = get_or_create_profile(db)
    ids = list(db.scalars(latest_match_ids_query(profile.id)))
    if not ids:
        return {}
    matches = list(db.scalars(_match_query().where(JobMatch.id.in_(ids))))
    return {item.job_id: item for item in matches}


def get_match(db: Session, match_id: UUID) -> JobMatch:
    match = db.scalar(_match_query().where(JobMatch.id == match_id))
    if match is None:
        raise AppError(404, "MATCH_NOT_FOUND", "The requested match does not exist.")
    return match


def _compatibility_status(match: JobMatch) -> str:
    breakdown = match.score_breakdown or {}
    if breakdown.get("technical_skills") is None or match.overall_score is None:
        return COMPATIBILITY_INSUFFICIENT
    return COMPATIBILITY_SCORED


def _skill_evidence_coverage(match: JobMatch) -> float | None:
    matches = list(match.requirement_matches or [])
    if not matches:
        return None
    concluded = {
        "verified_match",
        "related_partial",
        "confirmed_missing",
    }
    scored = [item for item in matches if item.get("requirement_type") != "unknown"]
    if not scored:
        return None
    done = sum(1 for item in scored if item.get("skill_status") in concluded)
    return round(100.0 * done / len(scored), 1)


def _requirement_matches_with_one_status(matches: list | None) -> list[dict]:
    aligned: list[dict] = []
    for item in matches or []:
        payload = dict(item)
        status = payload.get("skill_status")
        if status:
            payload["verification_status"] = status
        aligned.append(payload)
    return aligned


def serialize_match(match: JobMatch) -> MatchRead:
    job = match.job
    return MatchRead(
        id=match.id,
        job_id=match.job_id,
        candidate_id=match.candidate_id,
        title=job.title if job is not None else None,
        company_name=job.company_name if job is not None else None,
        location_text=job.location_text if job is not None else None,
        country=job.country if job is not None else None,
        job_status=job.status if job is not None else "new",
        overall_score=match.overall_score,
        coverage=match.coverage,
        recommendation=(
            "insufficient_evidence"
            if _compatibility_status(match) == COMPATIBILITY_INSUFFICIENT
            else match.recommendation
        ),
        scoring_version=match.scoring_version,
        score_disclaimer=match.score_disclaimer,
        score_is_hiring_probability=False,
        compatibility_status=_compatibility_status(match),
        confidence=_skill_evidence_coverage(match),
        skill_evidence_coverage=_skill_evidence_coverage(match),
        created_at=match.created_at,
        score_breakdown=ScoreBreakdown.model_validate(match.score_breakdown),
        strengths=list(match.strengths or []),
        gaps=list(match.gaps or []),
        unknowns=list(match.unknowns or []),
        concerns=list(match.concerns or []),
        missing_required_skills=list(match.missing_required_skills or []),
        missing_preferred_skills=list(match.missing_preferred_skills or []),
        requirement_matches=_requirement_matches_with_one_status(match.requirement_matches),
        evidence_refs=list(match.evidence_refs or []),
        profile_snapshot_version=match.profile_snapshot_version,
        job_snapshot_version=match.job_snapshot_version,
        weights_snapshot=dict(match.weights_snapshot or {}),
        match_run_id=match.match_run_id,
    )


def list_matches(
    db: Session,
    *,
    skip: int,
    limit: int,
    status: str | None,
    minimum_score: float | None,
    sort: str,
    order: str,
) -> tuple[list[JobMatch], int]:
    if sort not in MATCH_SORT_FIELDS:
        raise AppError(422, "VALIDATION_ERROR", "sort is not an allowed field.")
    if order not in {"asc", "desc"}:
        raise AppError(422, "VALIDATION_ERROR", "order must be asc or desc.")
    if minimum_score is not None and (minimum_score < 0 or minimum_score > 100):
        raise AppError(422, "VALIDATION_ERROR", "minimum_score must be between 0 and 100.")

    profile = get_or_create_profile(db)
    latest_ids = latest_match_ids_query(profile.id)
    query = _match_query().where(JobMatch.id.in_(latest_ids))
    if status:
        query = query.join(Job, Job.id == JobMatch.job_id).where(Job.status == status)
    if minimum_score is not None:
        query = query.where(
            JobMatch.overall_score.is_not(None), JobMatch.overall_score >= minimum_score
        )

    matches = list(db.scalars(query))
    reverse = order == "desc"

    def sort_key(item: JobMatch):
        if sort == "title":
            value = (item.job.title or "").lower() if item.job is not None else ""
            return (value, str(item.id))
        if sort == "created_at":
            return (item.created_at, str(item.id))
        if sort == "coverage":
            return (item.coverage, str(item.id))
        score = item.overall_score
        # Unknown scores sort last in both directions so they are not treated as zero.
        missing = score is None
        numeric = score if score is not None else 0.0
        return (missing, -numeric if reverse else numeric, str(item.id))

    matches.sort(key=sort_key, reverse=reverse if sort != "overall_score" else False)
    if sort == "overall_score" and not reverse:
        matches.sort(
            key=lambda item: (
                item.overall_score is None,
                item.overall_score if item.overall_score is not None else 0.0,
                str(item.id),
            )
        )
    total = len(matches)
    return matches[skip : skip + limit], total


def list_job_match_history(db: Session, job_id: UUID) -> list[JobMatch]:
    get_job(db, job_id)
    profile = get_or_create_profile(db)
    return list(
        db.scalars(
            _match_query()
            .where(JobMatch.job_id == job_id, JobMatch.candidate_id == profile.id)
            .order_by(JobMatch.created_at.desc(), JobMatch.id.desc())
        )
    )


def fail_interrupted_runs(db: Session) -> None:
    interrupted = list(db.scalars(select(MatchRun).where(MatchRun.status.in_(ACTIVE_STATUSES))))
    if not interrupted:
        return
    now = _now()
    for run in interrupted:
        run.status = "failed"
        run.error_code = "MATCH_INTERRUPTED"
        run.error_summary = "The match run was interrupted and can be retried."
        run.completed_at = now
    db.commit()
    logger.info("Marked %s interrupted match runs as failed", len(interrupted))
