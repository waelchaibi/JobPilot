from __future__ import annotations

import hashlib
import logging
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.ai.providers.base import LLMProviderError
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.modules.applications.models import Application, ApplicationEvent
from app.modules.applications.pipeline import can_transition as pipeline_can_transition
from app.modules.documents.models import Document
from app.modules.documents.storage import new_storage_key, read_bytes, write_bytes
from app.modules.execution.adapters.protocol import AdapterError
from app.modules.execution.adapters.registry import adapter_for_url, list_adapters
from app.modules.execution.browser import BrowserSession
from app.modules.execution.forms import login_required
from app.modules.execution.lifecycle import (
    ACTIVE_RUN_STATUSES,
    EXECUTION_STATUSES,
    TERMINAL_RUN_STATUSES,
    can_start,
    can_submit,
)
from app.modules.execution.mapping import map_fields, unresolved_required
from app.modules.execution.models import (
    ApplicationExecution,
    ApplicationExecutionEvidence,
    ApplicationExecutionForm,
    ApplicationExecutionIntervention,
    ApplicationExecutionMapping,
    ApplicationExecutionPolicy,
    ApplicationExecutionRun,
)
from app.modules.jobs.models import Job
from app.modules.jobs.service import get_job
from app.modules.preparation.facts import profile_facts_hash
from app.modules.preparation.models import (
    ApplicationPreparation,
    ApplicationPreparationAnswer,
    ApplicationPreparationVersion,
)
from app.modules.profile.service import get_or_create_profile

logger = logging.getLogger(__name__)

DISCLAIMER = (
    "Execution can fill and submit only on the synthetic local portal after explicit "
    "authorization. Real recruitment sites stay disabled."
)


def _now() -> datetime:
    return datetime.now(UTC)


def _execution_query():
    return select(ApplicationExecution).options(
        selectinload(ApplicationExecution.mappings),
        selectinload(ApplicationExecution.evidence),
    )


def get_or_create_policy(db: Session) -> ApplicationExecutionPolicy:
    profile = get_or_create_profile(db)
    policy = db.scalar(
        select(ApplicationExecutionPolicy).where(
            ApplicationExecutionPolicy.candidate_id == profile.id
        )
    )
    if policy is not None:
        return policy
    policy = ApplicationExecutionPolicy(
        candidate_id=profile.id,
        mode="preparation_only",
        paused=False,
        disabled=False,
    )
    db.add(policy)
    db.commit()
    db.refresh(policy)
    return policy


def policy_payload(db: Session) -> dict:
    policy = get_or_create_policy(db)
    return {
        "mode": policy.mode,
        "paused": policy.paused,
        "disabled": policy.disabled,
        "adapters": list_adapters(),
        "updated_at": policy.updated_at,
    }


def update_policy(db: Session, payload: dict) -> dict:
    policy = get_or_create_policy(db)
    if payload.get("mode") is not None:
        policy.mode = payload["mode"]
    if payload.get("paused") is not None:
        policy.paused = payload["paused"]
    if payload.get("disabled") is not None:
        policy.disabled = payload["disabled"]
    policy.updated_at = _now()
    db.commit()
    logger.info(
        "Updated execution policy mode=%s paused=%s disabled=%s",
        policy.mode,
        policy.paused,
        policy.disabled,
    )
    return policy_payload(db)


def _assert_policy_allows_start(policy: ApplicationExecutionPolicy) -> None:
    if policy.disabled:
        raise AppError(409, "EXECUTION_DISABLED", "Application execution is disabled.")
    if policy.paused:
        raise AppError(409, "EXECUTION_PAUSED", "Application execution is paused.")
    if policy.mode == "preparation_only":
        raise AppError(
            409,
            "PREPARATION_ONLY",
            "The current policy is preparation only. Execution start is refused.",
        )


def get_execution(db: Session, execution_id: UUID) -> ApplicationExecution:
    profile = get_or_create_profile(db)
    execution = db.scalar(
        _execution_query().where(
            ApplicationExecution.id == execution_id,
            ApplicationExecution.candidate_id == profile.id,
        )
    )
    if execution is None:
        raise AppError(404, "EXECUTION_NOT_FOUND", "The requested execution does not exist.")
    return execution


def _preparation_ready(db: Session, preparation_id: UUID) -> ApplicationPreparation:
    profile = get_or_create_profile(db)
    preparation = db.scalar(
        select(ApplicationPreparation).where(
            ApplicationPreparation.id == preparation_id,
            ApplicationPreparation.candidate_id == profile.id,
        )
    )
    if preparation is None:
        raise AppError(404, "PREPARATION_NOT_FOUND", "The requested preparation does not exist.")
    if preparation.status != "ready" or preparation.current_version <= 0:
        raise AppError(
            409,
            "PREPARATION_NOT_READY",
            "Mark the preparation ready before execution.",
        )
    return preparation


def get_or_create_execution(
    db: Session, preparation_id: UUID, destination_url: str | None = None
) -> ApplicationExecution:
    preparation = _preparation_ready(db, preparation_id)
    job = get_job(db, preparation.job_id)
    url = (destination_url or job.canonical_url or "").strip()
    if not url:
        raise AppError(
            409,
            "DESTINATION_NOT_ALLOWED",
            "The job has no synthetic local portal URL.",
        )
    try:
        adapter = adapter_for_url(url)
    except AdapterError as exc:
        raise AppError(409, exc.code, exc.message) from exc
    profile = get_or_create_profile(db)
    existing = db.scalar(
        _execution_query().where(
            ApplicationExecution.candidate_id == profile.id,
            ApplicationExecution.job_id == job.id,
        )
    )
    if existing is not None:
        return existing
    execution = ApplicationExecution(
        candidate_id=profile.id,
        job_id=job.id,
        preparation_id=preparation.id,
        preparation_version=preparation.current_version,
        adapter_key=adapter.adapter_key,
        destination_url=url,
        status="not_started",
        profile_snapshot_hash=profile_facts_hash(profile),
    )
    db.add(execution)
    db.commit()
    return get_execution(db, execution.id)


def list_executions(
    db: Session,
    *,
    skip: int,
    limit: int,
    job_id: UUID | None = None,
    status: str | None = None,
) -> tuple[list[tuple[ApplicationExecution, Job | None]], int]:
    if status is not None and status not in EXECUTION_STATUSES:
        raise AppError(422, "VALIDATION_ERROR", "Unknown execution status filter.")
    profile = get_or_create_profile(db)
    filters = [ApplicationExecution.candidate_id == profile.id]
    if job_id is not None:
        filters.append(ApplicationExecution.job_id == job_id)
    if status is not None:
        filters.append(ApplicationExecution.status == status)
    total = db.scalar(select(func.count()).select_from(ApplicationExecution).where(*filters))
    items = list(
        db.scalars(
            select(ApplicationExecution)
            .where(*filters)
            .order_by(ApplicationExecution.updated_at.desc(), ApplicationExecution.id.desc())
            .offset(skip)
            .limit(limit)
        )
    )
    jobs = {
        job.id: job
        for job in db.scalars(select(Job).where(Job.id.in_([item.job_id for item in items]))).all()
    } if items else {}
    return [(item, jobs.get(item.job_id)) for item in items], int(total or 0)


def _latest_form(db: Session, execution_id: UUID) -> ApplicationExecutionForm | None:
    return db.scalar(
        select(ApplicationExecutionForm)
        .where(ApplicationExecutionForm.execution_id == execution_id)
        .order_by(ApplicationExecutionForm.created_at.desc())
    )


def execution_payload(db: Session, execution: ApplicationExecution) -> dict:
    job = get_job(db, execution.job_id)
    policy = get_or_create_policy(db)
    preparation = db.get(ApplicationPreparation, execution.preparation_id)
    form = _latest_form(db, execution.id)
    mappings = [
        {
            "field_key": row.field_key,
            "field_label": row.field_label,
            "status": row.status,
            "source_kind": row.source_kind,
            "source_ref": row.source_ref,
            "value_present": row.value_present,
            "required": row.required,
            "mapped_value": row.mapped_value if row.source_kind == "document" else None,
        }
        for row in execution.mappings
    ]
    unresolved = [
        item
        for item in mappings
        if item["required"] and item["status"] == "unresolved"
    ]
    evidence = [
        {
            "id": str(row.id),
            "kind": row.kind,
            "confirmation_id": row.confirmation_id,
            "final_url": row.final_url,
            "reliable": row.reliable,
            "has_screenshot": bool(row.storage_key),
            "created_at": row.created_at.isoformat(),
        }
        for row in sorted(execution.evidence, key=lambda item: item.created_at)
    ]
    version = None
    tailored = None
    letter = None
    if preparation is not None and preparation.current_version:
        version = db.scalar(
            select(ApplicationPreparationVersion).where(
                ApplicationPreparationVersion.preparation_id == preparation.id,
                ApplicationPreparationVersion.version == execution.preparation_version,
            )
        )
        if version is not None and version.tailored_cv_document_id:
            document = db.get(Document, version.tailored_cv_document_id)
            if document is not None:
                tailored = {
                    "id": str(document.id),
                    "title": document.title,
                    "version": document.version,
                    "original_filename": document.original_filename,
                }
        if version is not None and version.cover_letter_document_id:
            document = db.get(Document, version.cover_letter_document_id)
            if document is not None:
                letter = {
                    "id": str(document.id),
                    "title": document.title,
                    "version": document.version,
                    "original_filename": document.original_filename,
                }
    return {
        "id": str(execution.id),
        "job_id": str(execution.job_id),
        "preparation_id": str(execution.preparation_id),
        "preparation_version": execution.preparation_version,
        "application_id": str(execution.application_id) if execution.application_id else None,
        "adapter_key": execution.adapter_key,
        "destination_url": execution.destination_url,
        "status": execution.status,
        "authorization_mode": execution.authorization_mode,
        "authorized_at": execution.authorized_at.isoformat() if execution.authorized_at else None,
        "policy": {
            "mode": policy.mode,
            "paused": policy.paused,
            "disabled": policy.disabled,
        },
        "disclaimer": DISCLAIMER,
        "synthetic_portal": True,
        "login_required": _login_intervention_open(db, execution.id),
        "job": {
            "id": str(job.id),
            "title": job.title,
            "company_name": job.company_name,
            "canonical_url": job.canonical_url,
        },
        "preparation_status": preparation.status if preparation is not None else None,
        "tailored_cv": tailored,
        "cover_letter": letter,
        "form": form.form_snapshot if form is not None else {},
        "challenge_kind": form.challenge_kind if form is not None else None,
        "mappings": mappings,
        "unresolved_fields": unresolved,
        "evidence": evidence,
        "created_at": execution.created_at,
        "updated_at": execution.updated_at,
    }


def _active_run(db: Session, execution_id: UUID) -> ApplicationExecutionRun | None:
    return db.scalar(
        select(ApplicationExecutionRun)
        .where(
            ApplicationExecutionRun.execution_id == execution_id,
            ApplicationExecutionRun.status.in_(ACTIVE_RUN_STATUSES),
        )
        .order_by(ApplicationExecutionRun.created_at.desc())
    )


def queue_execution_run(
    db: Session, execution_id: UUID, action: str
) -> tuple[ApplicationExecutionRun, bool]:
    execution = get_execution(db, execution_id)
    policy = get_or_create_policy(db)
    if action == "fill":
        _assert_policy_allows_start(policy)
        if execution.status == "submitted":
            execution.status = "duplicate_blocked"
            execution.updated_at = _now()
            db.commit()
            raise AppError(
                409,
                "DUPLICATE_SUBMISSION",
                "This job already has a verified submission.",
            )
        if execution.status == "submission_unverified":
            raise AppError(
                409,
                "SUBMISSION_UNVERIFIED",
                "The previous submit attempt is unverified. It is not retried automatically.",
            )
        if execution.status == "duplicate_blocked":
            raise AppError(
                409,
                "DUPLICATE_SUBMISSION",
                "A second submission of this job is blocked as a duplicate.",
            )
        if not can_start(execution.status) and execution.status != "queued":
            raise AppError(409, "INVALID_STATUS_TRANSITION", "This execution cannot be started.")
    elif action == "submit":
        _assert_policy_allows_start(policy)
        if execution.authorized_at is None:
            raise AppError(
                409,
                "AUTHORIZATION_REQUIRED",
                "Authorize this execution before submit.",
            )
        if not can_submit(execution.status):
            raise AppError(409, "INVALID_STATUS_TRANSITION", "This execution cannot be submitted.")
        if execution.status == "submission_unverified":
            raise AppError(
                409,
                "SUBMISSION_UNVERIFIED",
                "The previous submit attempt is unverified. It is not retried automatically.",
            )
    else:
        raise AppError(422, "VALIDATION_ERROR", "Unknown execution action.")
    active = _active_run(db, execution.id)
    if active is not None:
        return active, False
    execution.status = "queued"
    execution.updated_at = _now()
    run = ApplicationExecutionRun(
        execution_id=execution.id,
        candidate_id=execution.candidate_id,
        job_id=execution.job_id,
        action=action,
        status="queued",
        trigger_type="manual",
        adapter_key=execution.adapter_key,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run, True


def get_execution_run(db: Session, run_id: UUID) -> ApplicationExecutionRun:
    profile = get_or_create_profile(db)
    run = db.get(ApplicationExecutionRun, run_id)
    if run is None or run.candidate_id != profile.id:
        raise AppError(
            404, "EXECUTION_RUN_NOT_FOUND", "The requested execution run does not exist."
        )
    return run


def _login_intervention_open(db: Session, execution_id: UUID) -> bool:
    row = db.scalar(
        select(ApplicationExecutionIntervention).where(
            ApplicationExecutionIntervention.execution_id == execution_id,
            ApplicationExecutionIntervention.kind == "login",
            ApplicationExecutionIntervention.status == "open",
        )
    )
    return row is not None


def save_answers(
    db: Session, execution_id: UUID, answers: list[dict[str, str]]
) -> ApplicationExecution:
    execution = get_execution(db, execution_id)
    stored = {}
    for item in answers:
        key = (item.get("field_key") or item.get("question_key") or "").strip()
        text = (item.get("answer_text") or "").strip()
        if key and text:
            stored[key] = text
    if not stored:
        raise AppError(422, "VALIDATION_ERROR", "Provide at least one answer.")
    db.add(
        ApplicationExecutionIntervention(
            execution_id=execution.id,
            kind="missing_field",
            status="resolved",
            payload={"answers": stored},
        )
    )
    execution.updated_at = _now()
    db.commit()
    return get_execution(db, execution.id)


def _intervention_answers(db: Session, execution_id: UUID) -> dict[str, str]:
    rows = db.scalars(
        select(ApplicationExecutionIntervention).where(
            ApplicationExecutionIntervention.execution_id == execution_id,
            ApplicationExecutionIntervention.kind == "missing_field",
            ApplicationExecutionIntervention.status == "resolved",
        )
    )
    merged: dict[str, str] = {}
    for row in rows:
        payload = row.payload or {}
        answers = payload.get("answers") or {}
        if isinstance(answers, dict):
            merged.update({str(key): str(value) for key, value in answers.items() if value})
    return merged


def authorize_execution(db: Session, execution_id: UUID) -> ApplicationExecution:
    execution = get_execution(db, execution_id)
    policy = get_or_create_policy(db)
    _assert_policy_allows_start(policy)
    if execution.status != "awaiting_authorization":
        raise AppError(
            409,
            "INVALID_STATUS_TRANSITION",
            "Authorize only after the form is filled and waiting.",
        )
    unresolved = [
        row for row in execution.mappings if row.required and row.status == "unresolved"
    ]
    if unresolved:
        raise AppError(409, "UNRESOLVED_FIELDS", "Answer required fields before authorization.")
    execution.authorized_at = _now()
    execution.authorization_mode = policy.mode
    execution.updated_at = _now()
    db.add(
        ApplicationExecutionIntervention(
            execution_id=execution.id,
            kind="authorization",
            status="resolved",
            payload={
                "destination_url": execution.destination_url,
                "adapter_key": execution.adapter_key,
                "preparation_version": execution.preparation_version,
            },
        )
    )
    db.commit()
    logger.info("Authorized execution %s for adapter %s", execution.id, execution.adapter_key)
    return get_execution(db, execution.id)


def pause_execution(db: Session, execution_id: UUID) -> ApplicationExecution:
    execution = get_execution(db, execution_id)
    if execution.status in {"submitted", "submission_unverified", "cancelled"}:
        raise AppError(409, "INVALID_STATUS_TRANSITION", "This execution cannot be paused.")
    execution.status = "paused"
    execution.updated_at = _now()
    db.commit()
    return get_execution(db, execution.id)


def cancel_execution(db: Session, execution_id: UUID) -> ApplicationExecution:
    execution = get_execution(db, execution_id)
    if execution.status in {"submitted", "submission_unverified", "submitting"}:
        raise AppError(409, "INVALID_STATUS_TRANSITION", "This execution cannot be cancelled.")
    execution.status = "cancelled"
    execution.updated_at = _now()
    db.commit()
    return get_execution(db, execution.id)


def _store_screenshot(png: bytes | None) -> str | None:
    if not png:
        return None
    key = new_storage_key(".png")
    write_bytes(key, png)
    return key


def _replace_mappings(db: Session, execution: ApplicationExecution, mappings: list[dict]) -> None:
    for row in list(execution.mappings):
        db.delete(row)
    db.flush()
    for item in mappings:
        db.add(
            ApplicationExecutionMapping(
                execution_id=execution.id,
                field_key=item["field_key"],
                field_label=item["field_label"],
                status=item["status"],
                source_kind=item.get("source_kind"),
                source_ref=item.get("source_ref"),
                value_present=bool(item.get("value_present")),
                mapped_value=item.get("mapped_value"),
                required=bool(item.get("required")),
            )
        )


def _preparation_answers(db: Session, preparation: ApplicationPreparation) -> list[dict]:
    rows = db.scalars(
        select(ApplicationPreparationAnswer).where(
            ApplicationPreparationAnswer.preparation_id == preparation.id,
            ApplicationPreparationAnswer.version == preparation.current_version,
        )
    )
    return [
        {
            "question_key": row.question_key,
            "status": row.status,
            "answer_text": row.answer_text,
        }
        for row in rows
    ]


def _document_paths(
    db: Session, preparation: ApplicationPreparation, tmp: Path
) -> tuple[dict[str, str], str | None, str | None]:
    version = db.scalar(
        select(ApplicationPreparationVersion).where(
            ApplicationPreparationVersion.preparation_id == preparation.id,
            ApplicationPreparationVersion.version == preparation.current_version,
        )
    )
    files: dict[str, str] = {}
    cv_name = None
    letter_name = None
    if version is None:
        return files, cv_name, letter_name
    if version.tailored_cv_document_id:
        document = db.get(Document, version.tailored_cv_document_id)
        if document is not None:
            cv_name = document.original_filename or "tailored-cv.pdf"
            path = tmp / cv_name
            path.write_bytes(read_bytes(document.storage_key))
            files["tailored_cv"] = str(path)
    if version.cover_letter_document_id:
        document = db.get(Document, version.cover_letter_document_id)
        if document is not None:
            letter_name = document.original_filename or "cover-letter.pdf"
            path = tmp / letter_name
            path.write_bytes(read_bytes(document.storage_key))
            files["cover_letter"] = str(path)
    return files, cv_name, letter_name


def _preparation_hash(preparation: ApplicationPreparation) -> str:
    payload = f"{preparation.id}:{preparation.current_version}:{preparation.status}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _fail_run(
    db: Session,
    run: ApplicationExecutionRun,
    execution: ApplicationExecution | None,
    code: str,
    summary: str,
    status: str = "failed",
) -> None:
    run.status = "failed"
    run.error_code = code
    run.error_summary = summary
    run.completed_at = _now()
    if execution is not None and execution.status not in {"submitted", "submission_unverified"}:
        execution.status = status
        execution.updated_at = _now()
    db.commit()
    logger.info("Execution run %s failed with %s", run.id, code)


def _record_pipeline_submission(
    db: Session, execution: ApplicationExecution, confirmation_id: str
) -> None:
    profile = get_or_create_profile(db)
    application = db.scalar(
        select(Application).where(
            Application.candidate_id == profile.id, Application.job_id == execution.job_id
        )
    )
    now = _now()
    if application is None:
        application = Application(
            job_id=execution.job_id,
            candidate_id=profile.id,
            status="applied",
            applied_at=now,
            submitted_externally=True,
            last_activity_at=now,
        )
        db.add(application)
        db.flush()
    else:
        if application.status != "applied" and pipeline_can_transition(
            application.status, "applied"
        ):
            application.status = "applied"
        elif application.status not in {
            "applied",
            "screening",
            "interview",
            "assessment",
            "offer",
            "rejected",
            "withdrawn",
            "archived",
        }:
            application.status = "applied"
        if application.applied_at is None:
            application.applied_at = now
        application.submitted_externally = True
        application.last_activity_at = now
        application.updated_at = now
    db.add(
        ApplicationEvent(
            application_id=application.id,
            event_type="execution_submitted",
            description=(
                "Synthetic portal confirmation recorded. "
                f"Confirmation id {confirmation_id}."
            ),
            event_at=now,
            metadata_json={
                "confirmation_id": confirmation_id,
                "submitted_externally": True,
                "adapter_key": execution.adapter_key,
            },
        )
    )
    execution.application_id = application.id


def execute_execution_run(run_id: UUID) -> None:
    db = SessionLocal()
    try:
        run = db.get(ApplicationExecutionRun, run_id)
        if run is None:
            logger.warning("Execution run %s disappeared before execution", run_id)
            return
        if run.status in TERMINAL_RUN_STATUSES:
            return
        execution = db.get(ApplicationExecution, run.execution_id)
        if execution is None:
            return
        policy = get_or_create_policy(db)
        run.status = "running"
        run.started_at = _now()
        execution.status = "running" if run.action == "fill" else "submitting"
        execution.updated_at = _now()
        db.commit()

        if policy.disabled or policy.paused or policy.mode == "preparation_only":
            execution.status = "paused" if policy.paused else execution.status
            if policy.disabled or policy.mode == "preparation_only":
                execution.status = "failed"
            _fail_run(
                db,
                run,
                execution,
                "POLICY_BLOCKED",
                "Execution stopped because the policy no longer allows it.",
                status=execution.status,
            )
            return

        preparation = db.get(ApplicationPreparation, execution.preparation_id)
        if preparation is None or preparation.status != "ready":
            _fail_run(db, run, execution, "PREPARATION_NOT_READY", "The preparation is not ready.")
            return
        profile = get_or_create_profile(db)
        profile_hash_before = profile_facts_hash(profile)
        prep_hash_before = _preparation_hash(preparation)

        try:
            adapter = adapter_for_url(execution.destination_url)
        except AdapterError as exc:
            _fail_run(db, run, execution, exc.code, exc.message)
            return

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            files, cv_name, letter_name = _document_paths(db, preparation, tmp)
            try:
                with BrowserSession(db) as session:
                    adapter.open_application(session, execution.destination_url)
                    if session.page is not None and login_required(session.page):
                        db.add(
                            ApplicationExecutionIntervention(
                                execution_id=execution.id,
                                kind="login",
                                status="open",
                                payload={"reason": "manual_login_required"},
                            )
                        )
                        execution.status = "awaiting_user"
                        run.status = "succeeded"
                        run.completed_at = _now()
                        execution.updated_at = _now()
                        db.commit()
                        logger.info(
                            "Execution %s paused for manual login without filling credentials",
                            execution.id,
                        )
                        return
                    for row in db.scalars(
                        select(ApplicationExecutionIntervention).where(
                            ApplicationExecutionIntervention.execution_id == execution.id,
                            ApplicationExecutionIntervention.kind == "login",
                            ApplicationExecutionIntervention.status == "open",
                        )
                    ):
                        row.status = "resolved"
                    duplicate = adapter.already_applied(session)
                    if duplicate is not None:
                        key = _store_screenshot(duplicate.screenshot_png)
                        db.add(
                            ApplicationExecutionEvidence(
                                execution_id=execution.id,
                                kind="duplicate",
                                final_url=duplicate.final_url,
                                storage_key=key,
                                reliable=True,
                            )
                        )
                        execution.status = "duplicate_blocked"
                        run.status = "succeeded"
                        run.completed_at = _now()
                        execution.updated_at = _now()
                        db.commit()
                        logger.info("Execution %s blocked as duplicate", execution.id)
                        return
                    challenge = adapter.detect_challenge(session)
                    snapshot = adapter.extract_form(session)
                    db.add(
                        ApplicationExecutionForm(
                            execution_id=execution.id,
                            run_id=run.id,
                            form_snapshot={
                                "page_url": snapshot.page_url,
                                "fields": [
                                    {
                                        "field_key": field.field_key,
                                        "label": field.label,
                                        "field_type": field.field_type,
                                        "required": field.required,
                                    }
                                    for field in snapshot.fields
                                ],
                                "already_applied": snapshot.already_applied,
                            },
                            page_url=snapshot.page_url,
                            challenge_kind=challenge.kind if challenge else snapshot.challenge_kind,
                        )
                    )
                    if challenge is not None:
                        shot = session.page.screenshot(full_page=True) if session.page else None
                        db.add(
                            ApplicationExecutionEvidence(
                                execution_id=execution.id,
                                kind="challenge",
                                final_url=snapshot.page_url,
                                storage_key=_store_screenshot(shot),
                                reliable=True,
                            )
                        )
                        db.add(
                            ApplicationExecutionIntervention(
                                execution_id=execution.id,
                                kind="challenge",
                                status="open",
                                payload={"kind": challenge.kind},
                            )
                        )
                        execution.status = "blocked_challenge"
                        run.status = "succeeded"
                        run.completed_at = _now()
                        execution.updated_at = _now()
                        db.commit()
                        logger.info(
                            "Execution %s stopped on %s challenge without submit",
                            execution.id,
                            challenge.kind,
                        )
                        return

                    if run.action == "fill":
                        execution.status = "filling"
                        db.commit()
                        try:
                            mappings = map_fields(
                                snapshot.fields,
                                profile=profile,
                                preparation_answers=_preparation_answers(db, preparation),
                                intervention_answers=_intervention_answers(db, execution.id),
                                tailored_cv_name=cv_name,
                                cover_letter_name=letter_name,
                            )
                        except LLMProviderError as exc:
                            _fail_run(db, run, execution, exc.code, exc.message)
                            return
                        _replace_mappings(db, execution, mappings)
                        fill = adapter.fill_verified_fields(session, mappings, files)
                        db.add(
                            ApplicationExecutionEvidence(
                                execution_id=execution.id,
                                kind="filled_form",
                                final_url=session.page.url if session.page else snapshot.page_url,
                                storage_key=_store_screenshot(fill.screenshot_png),
                                reliable=False,
                            )
                        )
                        missing = unresolved_required(mappings)
                        if missing:
                            db.add(
                                ApplicationExecutionIntervention(
                                    execution_id=execution.id,
                                    kind="missing_field",
                                    status="open",
                                    payload={
                                        "fields": [item["field_key"] for item in missing],
                                    },
                                )
                            )
                            execution.status = "awaiting_user"
                        else:
                            execution.status = "awaiting_authorization"
                        run.status = "succeeded"
                        run.completed_at = _now()
                        execution.updated_at = _now()
                        db.commit()
                        logger.info(
                            "Execution %s fill finished with status %s",
                            execution.id,
                            execution.status,
                        )
                    elif run.action == "submit":
                        if execution.authorized_at is None:
                            _fail_run(
                                db,
                                run,
                                execution,
                                "AUTHORIZATION_REQUIRED",
                                "Submit requires explicit authorization.",
                                status="awaiting_authorization",
                            )
                            return
                        mappings = [
                            {
                                "field_key": row.field_key,
                                "status": row.status,
                                "mapped_value": row.mapped_value,
                            }
                            for row in db.scalars(
                                select(ApplicationExecutionMapping).where(
                                    ApplicationExecutionMapping.execution_id == execution.id
                                )
                            )
                        ]
                        adapter.fill_verified_fields(session, mappings, files)
                        adapter.submit(session)
                        confirmation = adapter.read_confirmation(session)
                        if confirmation is None or not confirmation.reliable:
                            shot = (
                                session.page.screenshot(full_page=True) if session.page else None
                            )
                            db.add(
                                ApplicationExecutionEvidence(
                                    execution_id=execution.id,
                                    kind="confirmation",
                                    final_url=session.page.url if session.page else None,
                                    storage_key=_store_screenshot(shot),
                                    reliable=False,
                                )
                            )
                            execution.status = "submission_unverified"
                            run.status = "succeeded"
                            run.completed_at = _now()
                            execution.updated_at = _now()
                            db.commit()
                            logger.info(
                                "Execution %s submit lacked reliable confirmation",
                                execution.id,
                            )
                            return
                        db.add(
                            ApplicationExecutionEvidence(
                                execution_id=execution.id,
                                kind="confirmation",
                                confirmation_id=confirmation.confirmation_id,
                                final_url=confirmation.final_url,
                                storage_key=_store_screenshot(confirmation.screenshot_png),
                                reliable=True,
                            )
                        )
                        execution.status = "submitted"
                        _record_pipeline_submission(db, execution, confirmation.confirmation_id)
                        run.status = "succeeded"
                        run.completed_at = _now()
                        execution.updated_at = _now()
                        db.commit()
                        logger.info(
                            "Execution %s recorded submitted after confirmation",
                            execution.id,
                        )
            except AdapterError as exc:
                db.rollback()
                run = db.get(ApplicationExecutionRun, run_id)
                execution = db.get(ApplicationExecution, run.execution_id) if run else None
                if run is None:
                    return
                status = "blocked_challenge" if exc.code == "CHALLENGE_PRESENT" else "failed"
                _fail_run(db, run, execution, exc.code, exc.message, status=status)
                return
            except Exception:
                db.rollback()
                run = db.get(ApplicationExecutionRun, run_id)
                execution = db.get(ApplicationExecution, run.execution_id) if run else None
                if run is None:
                    return
                if run.action == "submit":
                    if execution is not None:
                        execution.status = "submission_unverified"
                        execution.updated_at = _now()
                    run.status = "failed"
                    run.error_code = "SUBMISSION_UNVERIFIED"
                    run.error_summary = (
                        "The submit attempt ended without reliable confirmation. "
                        "It will not be retried automatically."
                    )
                    run.completed_at = _now()
                    db.commit()
                    logger.exception("Execution run %s ended unverified", run_id)
                    return
                _fail_run(db, run, execution, "EXECUTION_FAILED", "The execution run failed.")
                logger.exception("Execution run %s failed unexpectedly", run_id)
                return

        profile_after = get_or_create_profile(db)
        if profile_facts_hash(profile_after) != profile_hash_before:
            raise RuntimeError("Execution changed the saved profile.")
        preparation_after = db.get(ApplicationPreparation, execution.preparation_id)
        if (
            preparation_after is not None
            and _preparation_hash(preparation_after) != prep_hash_before
        ):
            raise RuntimeError("Execution changed the preparation package.")
    finally:
        db.close()


def list_evidence(db: Session, execution_id: UUID) -> list[ApplicationExecutionEvidence]:
    get_execution(db, execution_id)
    return list(
        db.scalars(
            select(ApplicationExecutionEvidence)
            .where(ApplicationExecutionEvidence.execution_id == execution_id)
            .order_by(ApplicationExecutionEvidence.created_at.asc())
        )
    )


def evidence_screenshot(
    db: Session, execution_id: UUID, evidence_id: UUID
) -> tuple[ApplicationExecutionEvidence, bytes]:
    get_execution(db, execution_id)
    row = db.get(ApplicationExecutionEvidence, evidence_id)
    if row is None or row.execution_id != execution_id or not row.storage_key:
        raise AppError(404, "EVIDENCE_NOT_FOUND", "The requested evidence does not exist.")
    return row, read_bytes(row.storage_key)
