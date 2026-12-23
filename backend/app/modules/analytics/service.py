from __future__ import annotations

import logging
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.modules.analytics.models import WeeklyReport
from app.modules.applications.models import Application, ApplicationEvent
from app.modules.applications.pipeline import APPLICATION_STATUSES
from app.modules.jobs.models import Job, JobRequirement
from app.modules.matching.models import JobMatch
from app.modules.notifications.models import Notification
from app.modules.profile.service import get_or_create_profile

logger = logging.getLogger(__name__)

SCORE_DISCLAIMER = (
    "Match scores are a prioritization aid. "
    "They are not a probability of interview, hiring, or success."
)


def _now() -> datetime:
    return datetime.now(UTC)


def week_start_for(day: date | None = None) -> date:
    current = day or _now().date()
    return current - timedelta(days=current.weekday())


def _window(week_start: date) -> tuple[datetime, datetime]:
    start = datetime(week_start.year, week_start.month, week_start.day, tzinfo=UTC)
    return start, start + timedelta(days=7)


def _score_bucket(score: float | None) -> str:
    if score is None:
        return "unknown"
    if score >= 75:
        return "75_plus"
    if score >= 50:
        return "50_to_74"
    return "below_50"


def build_weekly_payload(db: Session, week_start: date) -> dict:
    start, end = _window(week_start)
    profile = get_or_create_profile(db)
    jobs_discovered = int(
        db.scalar(
            select(func.count())
            .select_from(Job)
            .where(Job.first_seen_at >= start, Job.first_seen_at < end)
        )
        or 0
    )
    jobs_shortlisted = int(
        db.scalar(
            select(func.count()).select_from(Job).where(Job.status == "shortlisted")
        )
        or 0
    )
    matches = list(db.scalars(select(JobMatch).where(JobMatch.candidate_id == profile.id)))
    latest_by_job: dict[UUID, JobMatch] = {}
    for match in sorted(matches, key=lambda item: item.created_at):
        latest_by_job[match.job_id] = match
    distribution = Counter(_score_bucket(item.overall_score) for item in latest_by_job.values())
    applications = list(
        db.scalars(select(Application).where(Application.candidate_id == profile.id))
    )
    by_status = {status: 0 for status in APPLICATION_STATUSES}
    for application in applications:
        by_status[application.status] = by_status.get(application.status, 0) + 1
    created_this_week = sum(1 for item in applications if start <= item.created_at < end)
    now = _now()
    follow_ups_due = sum(
        1
        for item in applications
        if item.next_follow_up_at is not None and item.next_follow_up_at <= now
    )
    follow_ups_upcoming = sum(
        1
        for item in applications
        if item.next_follow_up_at is not None and now < item.next_follow_up_at < end
    )
    skill_rows = db.execute(
        select(JobRequirement.name, func.count())
        .join(Job, Job.id == JobRequirement.job_id)
        .where(Job.first_seen_at >= start, Job.first_seen_at < end)
        .group_by(JobRequirement.name)
        .order_by(func.count().desc(), JobRequirement.name.asc())
        .limit(10)
    ).all()
    outcomes = {
        "rejected": by_status.get("rejected", 0),
        "offer": by_status.get("offer", 0),
        "withdrawn": by_status.get("withdrawn", 0),
        "interview": by_status.get("interview", 0),
    }
    applied_or_later = sum(
        by_status.get(status, 0)
        for status in (
            "applied",
            "screening",
            "interview",
            "assessment",
            "offer",
            "rejected",
            "withdrawn",
        )
    )
    return {
        "week_start": week_start.isoformat(),
        "week_end": (week_start + timedelta(days=6)).isoformat(),
        "jobs_discovered": jobs_discovered,
        "jobs_shortlisted": jobs_shortlisted,
        "current_matches": len(latest_by_job),
        "match_score_distribution": {
            "unknown": distribution.get("unknown", 0),
            "below_50": distribution.get("below_50", 0),
            "50_to_74": distribution.get("50_to_74", 0),
            "75_plus": distribution.get("75_plus", 0),
        },
        "applications_total": len(applications),
        "applications_created": created_this_week,
        "applications_by_status": by_status,
        "applications_applied_or_later": applied_or_later,
        "outcomes": outcomes,
        "follow_ups_due": follow_ups_due,
        "follow_ups_upcoming": follow_ups_upcoming,
        "observed_skill_demand": [
            {"name": name, "count": int(count)} for name, count in skill_rows
        ],
        "score_disclaimer": SCORE_DISCLAIMER,
        "score_is_hiring_probability": False,
        "submitted_externally": False,
        "learning_loop_note": (
            "Observed shortlist, application, recruiter, interview and outcome signals can inform "
            "later search suggestions. JobPilot does not change preferences automatically."
        ),
    }


def generate_weekly_report(
    db: Session, *, week_start: date | None = None, trigger_type: str = "manual"
) -> WeeklyReport:
    start = week_start_for(week_start)
    payload = build_weekly_payload(db, start)
    report = db.scalar(select(WeeklyReport).where(WeeklyReport.week_start == start))
    now = _now()
    if report is None:
        report = WeeklyReport(
            week_start=start,
            trigger_type=trigger_type,
            payload=payload,
            generated_at=now,
        )
        db.add(report)
    else:
        report.trigger_type = trigger_type
        report.payload = payload
        report.generated_at = now
    db.commit()
    db.refresh(report)
    logger.info("Generated weekly report for week starting %s", start.isoformat())
    return report


def get_weekly_report(db: Session, week_start: date | None = None) -> WeeklyReport:
    start = week_start_for(week_start)
    report = db.scalar(select(WeeklyReport).where(WeeklyReport.week_start == start))
    if report is None:
        return generate_weekly_report(db, week_start=start, trigger_type="on_demand")
    return report


def generate_scheduled_weekly_report() -> str:
    db = SessionLocal()
    try:
        report = generate_weekly_report(db, trigger_type="scheduled")
        return str(report.id)
    finally:
        db.close()


def dashboard_summary(db: Session) -> dict:
    profile = get_or_create_profile(db)
    jobs_total = int(db.scalar(select(func.count()).select_from(Job)) or 0)
    jobs_shortlisted = int(
        db.scalar(select(func.count()).select_from(Job).where(Job.status == "shortlisted")) or 0
    )
    applications = list(
        db.scalars(select(Application).where(Application.candidate_id == profile.id))
    )
    by_status = {status: 0 for status in APPLICATION_STATUSES}
    for application in applications:
        by_status[application.status] = by_status.get(application.status, 0) + 1
    now = _now()
    follow_ups_due = sum(
        1
        for item in applications
        if item.next_follow_up_at is not None and item.next_follow_up_at <= now
    )
    unread = int(
        db.scalar(
            select(func.count()).select_from(Notification).where(Notification.read_at.is_(None))
        )
        or 0
    )
    return {
        "jobs_total": jobs_total,
        "jobs_shortlisted": jobs_shortlisted,
        "applications_total": len(applications),
        "applications_by_status": by_status,
        "follow_ups_due": follow_ups_due,
        "unread_notifications": unread,
        "score_is_hiring_probability": False,
        "submitted_externally": False,
    }


def dashboard_activity(db: Session, limit: int = 20) -> list[dict]:
    events = list(
        db.scalars(
            select(ApplicationEvent)
            .order_by(ApplicationEvent.event_at.desc(), ApplicationEvent.created_at.desc())
            .limit(limit)
        )
    )
    items = [
        {
            "id": str(event.id),
            "kind": event.event_type,
            "title": event.description,
            "occurred_at": event.event_at,
            "related_entity_type": "application",
            "related_entity_id": event.application_id,
        }
        for event in events
    ]
    if len(items) < limit:
        jobs = list(
            db.scalars(select(Job).order_by(Job.first_seen_at.desc()).limit(limit - len(items)))
        )
        items.extend(
            {
                "id": str(job.id),
                "kind": "job_seen",
                "title": job.title or "Imported listing",
                "occurred_at": job.first_seen_at,
                "related_entity_type": "job",
                "related_entity_id": job.id,
            }
            for job in jobs
        )
    items.sort(key=lambda item: item["occurred_at"], reverse=True)
    return items[:limit]
