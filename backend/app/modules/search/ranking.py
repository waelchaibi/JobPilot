"""Search ranking. Junior priority changes order only and never inflates scores."""

from __future__ import annotations

from app.modules.jobs.models import Job
from app.modules.search.filters import is_junior_listing


def junior_priority(job: Job, query: dict) -> bool:
    requested = [str(item).lower() for item in (query.get("experience_levels") or [])]
    prioritize = query.get("prioritize_junior", True)
    if requested and not any(
        marker in " ".join(requested) for marker in ("junior", "graduate", "entry", "intern", "0-2")
    ):
        return False
    if not requested and not prioritize:
        return False
    return is_junior_listing(job)


def sort_key(job: Job, score: float | None, query: dict) -> tuple:
    priority = 0 if junior_priority(job, query) else 1
    score_key = -(score if score is not None else -1)
    unknown_score = 1 if score is None else 0
    return (priority, unknown_score, score_key, job.title or "", str(job.id))
