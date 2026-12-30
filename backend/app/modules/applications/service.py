from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.ai.interview.schema import INTERVIEW_PREP_SCHEMA_VERSION
from app.ai.interview.service import prepare_interview_pack
from app.ai.prompts.loader import PREPARE_INTERVIEW_PROMPT_NAME, PREPARE_INTERVIEW_PROMPT_VERSION
from app.ai.providers.base import LLMProviderError
from app.ai.providers.factory import get_llm_provider
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.modules.applications.models import Application, ApplicationEvent, InterviewPrepRun
from app.modules.applications.pipeline import (
    APPLICATION_STATUSES,
    CLOSED_FOR_REMINDERS,
    allowed_next_statuses,
    can_transition,
)
from app.modules.applications.schemas import (
    ApplicationCreate,
    ApplicationEventCreate,
    ApplicationPatch,
    FollowUpRequest,
)
from app.modules.documents.evidence import collect_profile_evidence, render_evidence_block
from app.modules.documents.models import Document
from app.modules.jobs.analysis import get_current_requirements
from app.modules.jobs.models import Job
from app.modules.jobs.service import get_job
from app.modules.notifications.service import create_notification
from app.modules.profile.service import get_or_create_profile

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = {"queued", "running"}
TERMINAL_RUN_STATUSES = {"succeeded", "failed"}


def _now() -> datetime:
    return datetime.now(UTC)


def _application_query():
    return select(Application).options(selectinload(Application.events))


def _touch(application: Application) -> None:
    now = _now()
    application.last_activity_at = now
    application.updated_at = now
    if not application.submitted_externally:
        application.submitted_externally = False


def _add_event(
    db: Session,
    application: Application,
    *,
    event_type: str,
    description: str,
    event_at: datetime | None = None,
    metadata: dict | None = None,
) -> ApplicationEvent:
    event = ApplicationEvent(
        application_id=application.id,
        event_type=event_type,
        description=description,
        event_at=event_at or _now(),
        metadata_json=metadata or {},
    )
    db.add(event)
    _touch(application)
    return event


def _job_map(db: Session, job_ids: list[UUID]) -> dict[UUID, Job]:
    if not job_ids:
        return {}
    jobs = db.scalars(select(Job).where(Job.id.in_(job_ids))).all()
    return {job.id: job for job in jobs}


def application_payload(application: Application, job: Job | None = None) -> dict:
    return {
        "title": job.title if job is not None else None,
        "company_name": job.company_name if job is not None else None,
        "job_status": job.status if job is not None else None,
        "allowed_next_statuses": allowed_next_statuses(application.status),
        "submitted_externally": bool(application.submitted_externally),
        "pipeline_disclaimer": (
            "Pipeline status is separate from execution. "
            "A candidate-recorded applied status is not portal confirmation. "
            "Verified execution submission stores confirmation evidence."
        ),
    }


def list_applications(
    db: Session,
    *,
    skip: int,
    limit: int,
    status: str | None = None,
    job_id: UUID | None = None,
) -> tuple[list[tuple[Application, Job | None]], int]:
    if status is not None and status not in APPLICATION_STATUSES:
        raise AppError(422, "VALIDATION_ERROR", "Unknown application status filter.")
    profile = get_or_create_profile(db)
    filters = [Application.candidate_id == profile.id]
    if status is not None:
        filters.append(Application.status == status)
    if job_id is not None:
        filters.append(Application.job_id == job_id)
    total = db.scalar(select(func.count()).select_from(Application).where(*filters))
    items = list(
        db.scalars(
            select(Application)
            .where(*filters)
            .order_by(Application.last_activity_at.desc(), Application.id.desc())
            .offset(skip)
            .limit(limit)
        )
    )
    jobs = _job_map(db, [item.job_id for item in items])
    return [(item, jobs.get(item.job_id)) for item in items], int(total or 0)


def get_application(db: Session, application_id: UUID) -> Application:
    profile = get_or_create_profile(db)
    application = db.scalar(
        _application_query().where(
            Application.id == application_id, Application.candidate_id == profile.id
        )
    )
    if application is None:
        raise AppError(404, "APPLICATION_NOT_FOUND", "The requested application does not exist.")
    return application


def get_application_with_job(db: Session, application_id: UUID) -> tuple[Application, Job]:
    application = get_application(db, application_id)
    return application, get_job(db, application.job_id)


def get_job_for_application(db: Session, application: Application) -> Job:
    return get_job(db, application.job_id)


def create_application(db: Session, payload: ApplicationCreate) -> Application:
    job = get_job(db, payload.job_id)
    if job.status != "shortlisted":
        raise AppError(
            409,
            "JOB_NOT_SHORTLISTED",
            "Create an application only from a shortlisted job.",
        )
    profile = get_or_create_profile(db)
    existing = db.scalar(
        select(Application).where(
            Application.candidate_id == profile.id, Application.job_id == job.id
        )
    )
    if existing is not None:
        raise AppError(
            409,
            "APPLICATION_EXISTS",
            "An application already exists for this job.",
        )
    application = Application(
        job_id=job.id,
        candidate_id=profile.id,
        status="shortlisted",
        notes=payload.notes,
        submitted_externally=False,
        last_activity_at=_now(),
    )
    db.add(application)
    db.flush()
    _add_event(
        db,
        application,
        event_type="created",
        description="Application created from a shortlisted job. Nothing was submitted.",
        metadata={"job_id": str(job.id), "submitted_externally": False},
    )
    db.execute(
        update(Document)
        .where(Document.candidate_id == profile.id, Document.job_id == job.id)
        .values(application_id=application.id)
    )
    db.commit()
    logger.info(
        "Created application %s for job %s without external submission",
        application.id,
        job.id,
    )
    return get_application(db, application.id)


def update_application(db: Session, application_id: UUID, payload: ApplicationPatch) -> Application:
    application = get_application(db, application_id)
    if payload.status is None and payload.notes is None:
        raise AppError(422, "VALIDATION_ERROR", "Provide a status or notes to update.")
    if payload.status is not None:
        if payload.status not in APPLICATION_STATUSES:
            raise AppError(422, "VALIDATION_ERROR", "Unknown application status.")
        if not can_transition(application.status, payload.status):
            raise AppError(
                409,
                "INVALID_STATUS_TRANSITION",
                "That application status change is not allowed.",
            )
        if payload.status != application.status:
            previous = application.status
            application.status = payload.status
            if payload.status == "applied" and application.applied_at is None:
                application.applied_at = _now()
            _add_event(
                db,
                application,
                event_type="status_change",
                description=f"Status changed from {previous} to {payload.status}.",
                metadata={
                    "from_status": previous,
                    "to_status": payload.status,
                    "submitted_externally": False,
                },
            )
    if payload.notes is not None:
        application.notes = payload.notes
        _touch(application)
    db.commit()
    logger.info("Updated application %s without external submission", application.id)
    return get_application(db, application.id)


def list_events(db: Session, application_id: UUID) -> list[ApplicationEvent]:
    get_application(db, application_id)
    return list(
        db.scalars(
            select(ApplicationEvent)
            .where(ApplicationEvent.application_id == application_id)
            .order_by(ApplicationEvent.event_at.asc(), ApplicationEvent.created_at.asc())
        )
    )


def add_event(
    db: Session, application_id: UUID, payload: ApplicationEventCreate
) -> ApplicationEvent:
    application = get_application(db, application_id)
    event_at = payload.event_at or _now()
    if event_at.tzinfo is None:
        raise AppError(422, "VALIDATION_ERROR", "event_at must include a timezone.")
    event = _add_event(
        db,
        application,
        event_type=payload.event_type,
        description=payload.description,
        event_at=event_at,
        metadata={**payload.metadata, "submitted_externally": False, "recorded_by": "candidate"},
    )
    db.commit()
    db.refresh(event)
    logger.info("Recorded application event %s on %s", event.id, application.id)
    return event


def schedule_follow_up(db: Session, application_id: UUID, payload: FollowUpRequest) -> Application:
    application = get_application(db, application_id)
    if application.status in CLOSED_FOR_REMINDERS:
        raise AppError(
            409,
            "FOLLOW_UP_NOT_ALLOWED",
            "Follow-up reminders are not scheduled for closed applications.",
        )
    application.next_follow_up_at = payload.follow_up_at
    note = payload.note or "Follow-up scheduled. No message was sent."
    _add_event(
        db,
        application,
        event_type="follow_up_scheduled",
        description=note,
        metadata={
            "follow_up_at": payload.follow_up_at.isoformat(),
            "submitted_externally": False,
            "message_sent": False,
        },
    )
    db.commit()
    logger.info("Scheduled follow-up for application %s without sending a message", application.id)
    return get_application(db, application.id)


def evaluate_follow_up_reminders(db: Session | None = None) -> dict[str, int]:
    owns_session = db is None
    session = db or SessionLocal()
    created = 0
    skipped = 0
    try:
        now = _now()
        due = list(
            session.scalars(
                select(Application).where(
                    Application.next_follow_up_at.is_not(None),
                    Application.next_follow_up_at <= now,
                    Application.status.notin_(CLOSED_FOR_REMINDERS),
                )
            )
        )
        jobs = _job_map(session, [item.job_id for item in due])
        for application in due:
            due_at = application.next_follow_up_at
            if due_at is None:
                skipped += 1
                continue
            dedupe_key = f"follow_up:{application.id}:{due_at.isoformat()}"
            job = jobs.get(application.job_id)
            title = job.title if job is not None and job.title else "an application"
            notification = create_notification(
                session,
                notification_type="follow_up_due",
                title="Follow-up reminder",
                message=(
                    f"Follow-up is due for {title}. JobPilot does not send recruiter messages."
                ),
                related_entity_type="application",
                related_entity_id=application.id,
                dedupe_key=dedupe_key,
            )
            if notification is None:
                skipped += 1
                continue
            _add_event(
                session,
                application,
                event_type="reminder_due",
                description="Follow-up reminder created. No message was sent.",
                metadata={"follow_up_at": due_at.isoformat(), "message_sent": False},
            )
            created += 1
        session.commit()
        logger.info("Follow-up evaluation created %s reminders and skipped %s", created, skipped)
        return {"created": created, "skipped": skipped, "due": len(due)}
    except Exception:
        session.rollback()
        raise
    finally:
        if owns_session:
            session.close()


def queue_interview_prep(db: Session, application_id: UUID) -> tuple[InterviewPrepRun, bool]:
    application, job = get_application_with_job(db, application_id)
    if application.status == "archived":
        raise AppError(
            409,
            "INTERVIEW_PREP_NOT_ALLOWED",
            "Interview preparation is not available for archived applications.",
        )
    active = db.scalar(
        select(InterviewPrepRun)
        .where(
            InterviewPrepRun.application_id == application.id,
            InterviewPrepRun.status.in_(ACTIVE_STATUSES),
        )
        .order_by(InterviewPrepRun.created_at.desc())
    )
    if active is not None:
        return active, False
    run = InterviewPrepRun(
        candidate_id=application.candidate_id,
        application_id=application.id,
        job_id=job.id,
        status="queued",
        trigger_type="manual",
        prompt_name=PREPARE_INTERVIEW_PROMPT_NAME,
        prompt_version=PREPARE_INTERVIEW_PROMPT_VERSION,
        schema_version=INTERVIEW_PREP_SCHEMA_VERSION,
        usage_metadata={},
        input_references={"application_id": str(application.id), "job_id": str(job.id)},
        knows_interviewer_questions=False,
        submitted_externally=False,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    logger.info("Queued interview prep run %s for application %s", run.id, application.id)
    return run, True


def get_interview_prep_run(db: Session, run_id: UUID) -> InterviewPrepRun:
    run = db.get(InterviewPrepRun, run_id)
    if run is None:
        raise AppError(
            404,
            "INTERVIEW_PREP_RUN_NOT_FOUND",
            "The requested interview preparation run does not exist.",
        )
    return run


def get_latest_interview_prep(db: Session, application_id: UUID) -> InterviewPrepRun:
    get_application(db, application_id)
    run = db.scalar(
        select(InterviewPrepRun)
        .where(InterviewPrepRun.application_id == application_id)
        .order_by(InterviewPrepRun.created_at.desc(), InterviewPrepRun.id.desc())
    )
    if run is None:
        raise AppError(
            404,
            "INTERVIEW_PREP_NOT_FOUND",
            "No interview preparation pack exists for this application.",
        )
    return run


def _document_text_for_application(db: Session, application: Application) -> str | None:
    documents = list(
        db.scalars(
            select(Document)
            .where(
                Document.candidate_id == application.candidate_id,
                Document.job_id == application.job_id,
            )
            .order_by(Document.created_at.desc())
        )
    )
    parts: list[str] = []
    for document in documents:
        text = document.body_text or document.extracted_text
        if text:
            parts.append(f"{document.document_type} v{document.version}: {text[:1500]}")
    return "\n\n".join(parts) if parts else None


def execute_interview_prep_run(run_id: UUID) -> None:
    db = SessionLocal()
    try:
        run = db.get(InterviewPrepRun, run_id)
        if run is None:
            logger.warning("Interview prep run %s disappeared before execution", run_id)
            return
        if run.status in TERMINAL_RUN_STATUSES:
            return
        application = db.get(Application, run.application_id)
        if application is None:
            run.status = "failed"
            run.error_code = "APPLICATION_NOT_FOUND"
            run.error_summary = "The application no longer exists."
            run.completed_at = _now()
            db.commit()
            return
        job = get_job(db, run.job_id)
        profile = get_or_create_profile(db)
        run.status = "running"
        run.started_at = _now()
        run.submitted_externally = False
        run.knows_interviewer_questions = False
        db.commit()

        evidence = collect_profile_evidence(profile)
        _extraction, requirements = get_current_requirements(db, job.id)
        document_text = _document_text_for_application(db, application)
        context = {
            "job_title": job.title,
            "company_name": job.company_name,
            "job_description": job.original_description,
            "requirements": [
                {"name": item.name, "normalized_name": item.normalized_name}
                for item in requirements
            ],
            "evidence": [
                {
                    "id": item.id,
                    "entity_type": item.entity_type,
                    "label": item.label,
                    "text": item.text,
                }
                for item in evidence
            ],
        }
        provider = get_llm_provider()
        try:
            pack, metadata = prepare_interview_pack(
                provider,
                job_description=job.original_description,
                evidence_block=render_evidence_block(evidence),
                context=context,
                document_text=document_text,
            )
        except LLMProviderError as exc:
            db.rollback()
            run = db.get(InterviewPrepRun, run_id)
            if run is None:
                return
            run.status = "failed"
            run.provider = provider.name
            run.error_code = exc.code
            run.error_summary = exc.message
            run.submitted_externally = False
            run.knows_interviewer_questions = False
            run.completed_at = _now()
            db.commit()
            logger.info("Interview prep run %s failed with %s", run_id, exc.code)
            return

        run = db.get(InterviewPrepRun, run_id)
        application = db.get(Application, run.application_id) if run is not None else None
        if run is None or application is None:
            return
        run.status = "succeeded"
        run.provider = metadata["provider"]
        run.model_name = metadata["model_name"]
        run.model_version = metadata["model_version"]
        run.usage_metadata = metadata["usage"]
        run.output_pack = pack.model_dump()
        run.knows_interviewer_questions = False
        run.submitted_externally = False
        run.error_code = None
        run.error_summary = None
        run.completed_at = _now()
        _add_event(
            db,
            application,
            event_type="interview_prep",
            description=(
                "Interview preparation pack generated. These prompts are not the interviewer's "
                "actual questions."
            ),
            metadata={"run_id": str(run.id), "knows_interviewer_questions": False},
        )
        db.commit()
        logger.info(
            "Interview prep run %s stored a pack for application %s", run.id, application.id
        )
    except Exception:
        db.rollback()
        run = db.get(InterviewPrepRun, run_id)
        if run is not None and run.status not in TERMINAL_RUN_STATUSES:
            run.status = "failed"
            run.error_code = "INTERVIEW_PREP_FAILED"
            run.error_summary = "The interview preparation run failed."
            run.submitted_externally = False
            run.knows_interviewer_questions = False
            run.completed_at = _now()
            db.commit()
        logger.exception("Interview prep run %s failed unexpectedly", run_id)
    finally:
        db.close()
