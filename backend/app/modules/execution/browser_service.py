from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.execution.adapters.allowlist import destination_allowed
from app.modules.execution.adapters.protocol import AdapterError
from app.modules.execution.browser import (
    get_browser_manager,
    get_or_create_session,
    public_url,
)
from app.modules.execution.lifecycle import ACTIVE_RUN_STATUSES
from app.modules.execution.models import (
    ApplicationBrowserSession,
    ApplicationExecution,
    ApplicationExecutionRun,
)
from app.modules.profile.service import get_or_create_profile

logger = logging.getLogger(__name__)

DISCLAIMER = (
    "JobPilot Browser is a dedicated persistent browser. Sign in yourself. "
    "Opening a site does not mean that platform is supported. "
    "Real recruitment sites stay disabled until automation is permitted."
)


def _now() -> datetime:
    return datetime.now(UTC)


def browser_payload(db: Session) -> dict:
    get_or_create_profile(db)
    row = get_browser_manager().refresh(db)
    return {
        "status": row.status,
        "login_state": row.login_state,
        "current_url": row.current_url,
        "current_host": row.current_host,
        "lock_owner": row.lock_owner,
        "locked": bool(row.lock_owner),
        "last_error_code": row.last_error_code,
        "last_error_summary": row.last_error_summary,
        "disclaimer": DISCLAIMER,
        "supported_platform": False,
        "synthetic_portal_only": True,
        "updated_at": row.updated_at,
    }


def mark_browser_starting(db: Session) -> None:
    row = current_session(db)
    if row.status in {"ready", "awaiting_login", "busy", "blocked_challenge"}:
        return
    row.status = "starting"
    row.last_error_code = None
    row.last_error_summary = None
    row.updated_at = _now()
    db.commit()


def start_browser(db: Session) -> dict:
    try:
        get_browser_manager().start(db)
    except AppError:
        raise
    return browser_payload(db)


def stop_browser(db: Session) -> dict:
    get_browser_manager().stop(db)
    return browser_payload(db)


def restart_browser(db: Session) -> dict:
    get_browser_manager().restart(db)
    return browser_payload(db)


def open_browser_url(db: Session, url: str) -> dict:
    cleaned = (url or "").strip()
    if not destination_allowed(cleaned):
        raise AppError(
            409,
            "DESTINATION_NOT_ALLOWED",
            "The JobPilot browser can open only the synthetic local portal.",
        )
    try:
        get_browser_manager().goto(db, cleaned)
    except AdapterError as exc:
        raise AppError(409, exc.code, exc.message) from exc
    return browser_payload(db)


def confirm_browser_login(db: Session) -> dict:
    try:
        get_browser_manager().confirm_login(db)
    except AppError:
        raise
    return browser_payload(db)


def recover_interrupted_work(db: Session) -> dict[str, int]:
    recovered_runs = 0
    unverified = 0
    runs = list(
        db.scalars(
            select(ApplicationExecutionRun).where(
                ApplicationExecutionRun.status.in_(ACTIVE_RUN_STATUSES)
            )
        )
    )
    for run in runs:
        execution = db.get(ApplicationExecution, run.execution_id)
        run.status = "failed"
        run.completed_at = _now()
        if run.action == "submit" or (execution is not None and execution.status == "submitting"):
            run.error_code = "SUBMISSION_UNVERIFIED"
            run.error_summary = (
                "The submit attempt ended without reliable confirmation. "
                "It will not be retried automatically."
            )
            if execution is not None:
                execution.status = "submission_unverified"
                execution.updated_at = _now()
            unverified += 1
        else:
            run.error_code = "EXECUTION_INTERRUPTED"
            run.error_summary = "The execution run stopped because the worker restarted."
            if execution is not None and execution.status not in {
                "submitted",
                "submission_unverified",
                "cancelled",
            }:
                execution.status = "failed"
                execution.updated_at = _now()
        recovered_runs += 1
    sessions = list(db.scalars(select(ApplicationBrowserSession)))
    stopped = 0
    for row in sessions:
        if row.status not in {"stopped"}:
            row.status = "stopped"
            row.lock_owner = None
            row.lock_acquired_at = None
            row.lock_expires_at = None
            row.updated_at = _now()
            stopped += 1
    db.commit()
    logger.info(
        "Recovered interrupted execution runs=%s unverified=%s browsers=%s",
        recovered_runs,
        unverified,
        stopped,
    )
    return {"runs": recovered_runs, "unverified": unverified, "browsers": stopped}


def current_session(db: Session) -> ApplicationBrowserSession:
    profile = get_or_create_profile(db)
    return get_or_create_session(db, profile.id)


def safe_current_url(url: str | None) -> str | None:
    if url and destination_allowed(url):
        return public_url(url)
    return None
