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


def adjust_recommendation(
    recommendation: str,
    job: Job,
    query: dict,
    *,
    overall_score: float | None,
    compatibility_status: str,
    seniority_score: float | None,
    missing_required_skills: list[str] | None = None,
    technical_score: float | None = None,
) -> str:
    """Apply seniority and missing-skill policy without changing compatibility scores."""
    if recommendation == "insufficient_evidence":
        return recommendation

    adjusted = recommendation
    required_gaps = list(missing_required_skills or [])
    if required_gaps and technical_score is not None and technical_score <= 35:
        adjusted = "low_priority"
    elif len(required_gaps) >= 2 and (overall_score or 0) < 65:
        adjusted = "low_priority"
    elif required_gaps and technical_score is not None and technical_score < 45:
        adjusted = "low_priority" if adjusted != "low_priority" else adjusted

    if not _junior_search(query):
        return adjusted
    if is_senior_listing(job):
        if seniority_score is None or seniority_score < 70:
            return "low_priority"
        return "low_priority"
    if seniority_score is not None and seniority_score < 60:
        adjusted = "low_priority" if adjusted == "prioritize" else adjusted
    if recommendation == "prioritize" and seniority_score is not None and seniority_score < 80:
        adjusted = "consider"
    return adjusted


def sort_key(job: Job, score: float | None, query: dict) -> tuple:
    band = experience_band(job, query)
    if score is None:
        # Junior priority must not lift a listing that has no compared score.
        band = 3
    score_key = -(score if score is not None else -1)
    unknown_score = 1 if score is None else 0
    return (band, unknown_score, score_key, job.title or "", str(job.id))
