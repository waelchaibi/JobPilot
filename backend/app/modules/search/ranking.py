"""Search ranking. Junior priority changes order only and never inflates scores."""

from __future__ import annotations

from app.modules.jobs.models import Job, JobRequirement
from app.modules.matching.models import JobMatch
from app.modules.search.filters import is_junior_listing, is_senior_listing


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


def _junior_search(query: dict) -> bool:
    requested = [str(item).lower() for item in (query.get("experience_levels") or [])]
    if requested:
        return any(
            marker in " ".join(requested)
            for marker in ("junior", "graduate", "entry", "intern", "0-2")
        )
    return bool(query.get("prioritize_junior", True))


def experience_band(job: Job, query: dict) -> int:
    if not _junior_search(query):
        return 0
    if junior_priority(job, query):
        return 0
    if is_senior_listing(job):
        return 2
    return 1


def compatibility_score(match: JobMatch | None, requirements: list[JobRequirement]) -> float | None:
    del requirements
    if match is None or match.overall_score is None:
        return None
    return match.overall_score


def technical_fit_compared(match: JobMatch | None) -> bool:
    if match is None:
        return False
    breakdown = match.score_breakdown or {}
    return breakdown.get("technical_skills") is not None


def sort_key(job: Job, score: float | None, query: dict) -> tuple:
    band = experience_band(job, query)
    if score is None:
        # Junior priority must not lift a listing that has no compared score.
        band = 3
    score_key = -(score if score is not None else -1)
    unknown_score = 1 if score is None else 0
    return (band, unknown_score, score_key, job.title or "", str(job.id))
