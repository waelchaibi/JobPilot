"""Supplement live connector results with matching jobs already stored locally."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.jobs.models import Job
from app.modules.search.filters import job_matches_query

DEFAULT_SUPPLEMENT_DAYS = 60
DEFAULT_SUPPLEMENT_LIMIT = 250


@dataclass(frozen=True)
class DatabaseSupplementResult:
    count: int
    job_ids: tuple[str, ...]


def supplement_matching_jobs_from_database(
    db: Session,
    *,
    query: dict[str, Any],
    ingested_job_ids: list[UUID],
    max_jobs: int = DEFAULT_SUPPLEMENT_LIMIT,
    max_age_days: int = DEFAULT_SUPPLEMENT_DAYS,
) -> DatabaseSupplementResult:
    """Add recently seen DB jobs that pass the same hard filters as live discovery."""
    if max_jobs <= 0:
        return DatabaseSupplementResult(0, ())
    cutoff = datetime.now(UTC) - timedelta(days=max_age_days)
    already = set(ingested_job_ids)
    added: list[str] = []
    candidates = db.scalars(
        select(Job)
        .where(
            Job.last_seen_at.is_not(None),
            Job.last_seen_at >= cutoff,
            Job.original_description.is_not(None),
        )
        .order_by(Job.last_seen_at.desc())
        .limit(max(500, max_jobs * 4))
    )
    for job in candidates:
        if job.id in already:
            continue
        if not job_matches_query(job, query):
            continue
        ingested_job_ids.append(job.id)
        already.add(job.id)
        added.append(str(job.id))
        if len(added) >= max_jobs:
            break
    return DatabaseSupplementResult(len(added), tuple(added))