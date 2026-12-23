import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.extraction.schema import EXTRACTION_SCHEMA_VERSION, JobExtractionResult
from app.ai.extraction.service import extract_job_requirements
from app.ai.prompts.loader import EXTRACT_JOB_PROMPT_NAME, EXTRACT_JOB_PROMPT_VERSION
from app.ai.providers.base import LLMProviderError
from app.ai.providers.factory import get_llm_provider
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.modules.jobs.models import ExtractionRun, Job, JobRequirement
from app.modules.jobs.service import get_job

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = {"queued", "running"}
TERMINAL_STATUSES = {"succeeded", "failed"}
EXTRACTION_VERSION = (
    f"{EXTRACT_JOB_PROMPT_NAME}_{EXTRACT_JOB_PROMPT_VERSION}/schema_{EXTRACTION_SCHEMA_VERSION}"
)


def _now() -> datetime:
    return datetime.now(UTC)


def get_extraction_run(db: Session, job_id: UUID, run_id: UUID) -> ExtractionRun:
    get_job(db, job_id)
    run = db.scalar(
        select(ExtractionRun).where(ExtractionRun.id == run_id, ExtractionRun.job_id == job_id)
    )
    if run is None:
        raise AppError(
            404, "EXTRACTION_RUN_NOT_FOUND", "The requested extraction run does not exist."
        )
    return run


def list_extraction_runs(db: Session, job_id: UUID) -> list[ExtractionRun]:
    get_job(db, job_id)
    return list(
        db.scalars(
            select(ExtractionRun)
            .where(ExtractionRun.job_id == job_id)
            .order_by(ExtractionRun.created_at.desc(), ExtractionRun.id.desc())
        )
    )


def _latest_run(db: Session, job_id: UUID) -> ExtractionRun | None:
    return db.scalar(
        select(ExtractionRun)
        .where(ExtractionRun.job_id == job_id)
        .order_by(ExtractionRun.created_at.desc(), ExtractionRun.id.desc())
    )


def _latest_successful_run(db: Session, job_id: UUID) -> ExtractionRun | None:
    return db.scalar(
        select(ExtractionRun)
        .where(ExtractionRun.job_id == job_id, ExtractionRun.status == "succeeded")
        .order_by(ExtractionRun.completed_at.desc(), ExtractionRun.created_at.desc())
    )


def queue_job_analysis(db: Session, job_id: UUID) -> tuple[ExtractionRun, bool]:
    job = get_job(db, job_id)
    active = db.scalar(
        select(ExtractionRun)
        .where(ExtractionRun.job_id == job_id, ExtractionRun.status.in_(ACTIVE_STATUSES))
        .order_by(ExtractionRun.created_at.desc())
    )
    if active is not None:
        logger.info("Reusing in-flight extraction run %s for job %s", active.id, job_id)
        return active, False

    previous = _latest_run(db, job_id)
    retry_of = previous.id if previous is not None and previous.status == "failed" else None
    run = ExtractionRun(
        job_id=job.id,
        status="queued",
        trigger_type="manual",
        prompt_name=EXTRACT_JOB_PROMPT_NAME,
        prompt_version=EXTRACT_JOB_PROMPT_VERSION,
        schema_version=EXTRACTION_SCHEMA_VERSION,
        input_content_hash=job.description_hash,
        retry_of_run_id=retry_of,
        usage_metadata={},
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    logger.info("Queued extraction run %s for job %s", run.id, job_id)
    return run, True


def _attempt_number(db: Session, job_id: UUID, run_id: UUID) -> int:
    run_ids = list(
        db.scalars(
            select(ExtractionRun.id)
            .where(ExtractionRun.job_id == job_id)
            .order_by(ExtractionRun.created_at.asc(), ExtractionRun.id.asc())
        )
    )
    try:
        return run_ids.index(run_id) + 1
    except ValueError:
        return len(run_ids) or 1


def _persist_requirements(
    db: Session, job: Job, run: ExtractionRun, result: JobExtractionResult
) -> None:
    for item in result.requirements:
        db.add(
            JobRequirement(
                job_id=job.id,
                extraction_run_id=run.id,
                name=item.name,
                normalized_name=item.normalized_name or " ".join(item.name.lower().split()),
                requirement_type=item.requirement_type,
                category=item.category,
                importance=item.importance,
                evidence_text=item.evidence_text,
                confidence=item.confidence,
                extraction_version=EXTRACTION_VERSION,
            )
        )


def execute_extraction_run(run_id: UUID) -> None:
    db = SessionLocal()
    try:
        run = db.get(ExtractionRun, run_id)
        if run is None:
            logger.warning("Extraction run %s disappeared before execution", run_id)
            return
        if run.status in TERMINAL_STATUSES:
            return
        job = db.get(Job, run.job_id)
        if job is None:
            run.status = "failed"
            run.error_code = "JOB_NOT_FOUND"
            run.error_summary = "The requested job does not exist."
            run.completed_at = _now()
            db.commit()
            return

        run.status = "running"
        run.started_at = _now()
        db.commit()

        attempt_number = _attempt_number(db, job.id, run.id)
        provider = get_llm_provider()
        try:
            result, metadata = extract_job_requirements(
                provider,
                job.original_description,
                attempt_number=attempt_number,
            )
        except LLMProviderError as exc:
            db.rollback()
            run = db.get(ExtractionRun, run_id)
            if run is None:
                return
            run.status = "failed"
            run.provider = provider.name
            run.error_code = exc.code
            run.error_summary = exc.message
            run.completed_at = _now()
            db.commit()
            logger.info("Extraction run %s failed with %s", run_id, exc.code)
            return

        run = db.get(ExtractionRun, run_id)
        job = db.get(Job, run.job_id) if run is not None else None
        if run is None or job is None:
            return
        _persist_requirements(db, job, run, result)
        run.status = "succeeded"
        run.provider = metadata["provider"]
        run.model_name = metadata["model_name"]
        run.model_version = metadata["model_version"]
        run.output_snapshot = result.model_dump()
        run.usage_metadata = metadata["usage"]
        run.error_code = None
        run.error_summary = None
        run.completed_at = _now()
        db.commit()
        logger.info("Extraction run %s succeeded for job %s", run.id, job.id)
        try:
            from app.modules.matching.service import match_job_now

            match_job_now(db, job.id, trigger_type="extraction")
        except Exception:
            logger.exception("Matching after extraction failed for job %s", job.id)
    except Exception:
        db.rollback()
        run = db.get(ExtractionRun, run_id)
        if run is not None and run.status not in TERMINAL_STATUSES:
            run.status = "failed"
            run.error_code = "EXTRACTION_FAILED"
            run.error_summary = "The extraction run failed."
            run.completed_at = _now()
            db.commit()
        logger.exception("Extraction run %s failed unexpectedly", run_id)
    finally:
        db.close()


def get_current_requirements(
    db: Session, job_id: UUID
) -> tuple[ExtractionRun | None, list[JobRequirement]]:
    get_job(db, job_id)
    run = _latest_successful_run(db, job_id)
    if run is None:
        return None, []
    requirements = list(
        db.scalars(
            select(JobRequirement)
            .where(JobRequirement.extraction_run_id == run.id)
            .order_by(JobRequirement.created_at.asc(), JobRequirement.name.asc())
        )
    )
    return run, requirements


def fail_interrupted_runs(db: Session) -> None:
    interrupted = list(
        db.scalars(select(ExtractionRun).where(ExtractionRun.status.in_(ACTIVE_STATUSES)))
    )
    if not interrupted:
        return
    now = _now()
    for run in interrupted:
        run.status = "failed"
        run.error_code = "EXTRACTION_INTERRUPTED"
        run.error_summary = "The extraction run was interrupted and can be retried."
        run.completed_at = now
    db.commit()
    logger.info("Marked %s interrupted extraction runs as failed", len(interrupted))
