"""Apply search filters after discovery. Unknown values are not treated as negatives."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any

from app.modules.jobs.models import Job
from app.modules.search.locations import location_matches
from app.modules.search.normalize import plain_text

JUNIOR_MARKERS = (
    "junior",
    "graduate",
    "entry-level",
    "entry level",
    "intern",
    "internship",
    "stagiaire",
    "stage",
    "0-2",
    "0–2",
    "débutant",
    "debutant",
)
SENIOR_MARKERS = ("senior", "lead", "staff", "principal", "head of", "director")
# Seniority words in a role query affect ranking, not whether a listing is analyzed.
_OPTIONAL_ROLE_TOKENS = frozenset(
    {
        "junior",
        "graduate",
        "grad",
        "senior",
        "intern",
        "internship",
        "entry",
        "level",
        "mid",
        "staff",
        "lead",
        "principal",
        "stagiaire",
        "stage",
        "debutant",
        "débutant",
        "0-2",
        "0–2",
    }
)


def _blob(job: Job) -> str:
    return " ".join(
        part
        for part in [
            job.title or "",
            job.company_name or "",
            job.location_text or "",
            job.country or "",
            plain_text(job.original_description),
        ]
        if part
    ).lower()


def _option_in_blob(blob: str, option: str) -> bool:
    if " " in option:
        return option in blob
    if option == "scientist":
        return (
            re.search(rf"(?<![a-z0-9]){re.escape(option)}(?![a-z0-9])", blob) is not None
            or re.search(r"(?<![a-z0-9])scientists(?![a-z0-9])", blob) is not None
        )
    return re.search(rf"(?<![a-z0-9]){re.escape(option)}(?![a-z0-9])", blob) is not None


def _marker_in(text: str, marker: str) -> bool:
    if not text or not marker:
        return False
    return re.search(rf"(?<![a-z0-9]){re.escape(marker)}(?![a-z0-9])", text) is not None


def role_matches_text(blob: str, role: str | None) -> bool:
    if not role or not role.strip():
        return True
    haystack = blob.lower()
    needle = role.strip().lower()
    if needle in haystack:
        return True
    raw_tokens = [token for token in needle.replace("/", " ").split() if len(token) > 1]
    tokens = [token for token in raw_tokens if token not in _OPTIONAL_ROLE_TOKENS]
    if not raw_tokens:
        return True
    if not tokens:
        return True
    synonyms = {
        "ai": ("ai", "artificial intelligence", "machine learning", "ml"),
        "ml": ("ml", "machine learning", "ai"),
        "data": ("data",),
        "engineer": ("engineer", "engineering"),
        "scientist": ("scientist", "scientists", "science"),
    }
    for token in tokens:
        options = synonyms.get(token, (token,))
        if any(_option_in_blob(haystack, option) for option in options):
            continue
        if token == "engineer" and _option_in_blob(haystack, "enineer"):
            continue
        return False
    return True


def role_matches_job(job: Job, role: str | None) -> bool:
    title = (job.title or "").strip()
    if title:
        return role_matches_text(title, role)
    return role_matches_text(_blob(job), role)


def is_junior_listing(job: Job) -> bool:
    seniority = (job.seniority or "").lower()
    title = (job.title or "").lower()
    if any(_marker_in(seniority, marker) for marker in ("junior", "graduate", "entry", "intern")):
        return True
    if any(_marker_in(title, marker) for marker in JUNIOR_MARKERS):
        return True
    return False


def is_senior_listing(job: Job) -> bool:
    if is_junior_listing(job):
        return False
    seniority = (job.seniority or "").lower()
    title = (job.title or "").lower()
    return any(
        _marker_in(seniority, marker) or _marker_in(title, marker) for marker in SENIOR_MARKERS
    )


def _contains_any(blob: str, values: list[str]) -> bool:
    return any(value.strip().lower() in blob for value in values if value and value.strip())


def job_matches_query(job: Job, query: dict[str, Any]) -> bool:
    blob = _blob(job)
    role = str(query.get("role") or "").strip().lower()
    if role and not role_matches_job(job, role):
        return False
    locations = [str(item) for item in (query.get("locations") or []) if str(item).strip()]
    if locations and not location_matches(
        requested=locations,
        location_text=job.location_text,
        country=job.country,
        work_arrangement=job.work_arrangement,
        radius_km=query.get("radius_km"),
    ):
        return False
    keywords = [str(item) for item in (query.get("keywords") or []) if str(item).strip()]
    if keywords and not _contains_any(blob, keywords):
        return False
    exclusions = [str(item) for item in (query.get("exclusions") or []) if str(item).strip()]
    if exclusions and _contains_any(blob, exclusions):
        return False
    companies = [
        str(item) for item in (query.get("company_preferences") or []) if str(item).strip()
    ]
    if companies and job.company_name and not _contains_any(job.company_name.lower(), companies):
        return False
    arrangements = [
        str(item).lower() for item in (query.get("work_arrangements") or []) if str(item).strip()
    ]
    if arrangements and job.work_arrangement and job.work_arrangement.lower() not in arrangements:
        return False
    contracts = [
        str(item).lower() for item in (query.get("contract_types") or []) if str(item).strip()
    ]
    if contracts and job.contract_type and job.contract_type.lower() not in contracts:
        return False
    salary_min = query.get("salary_min")
    if salary_min is not None and job.salary_max is not None and job.salary_max < int(salary_min):
        return False
    published_within_days = query.get("published_within_days")
    if published_within_days and job.published_at is not None:
        cutoff = datetime.now(UTC) - timedelta(days=int(published_within_days))
        published = job.published_at
        if published.tzinfo is None:
            published = published.replace(tzinfo=UTC)
        if published < cutoff:
            return False
    # Experience levels rank matching listings first. They do not exclude other
    # levels unless the candidate also adds exclusions.
    return True


def query_exclusion_reason(job: Job, query: dict[str, Any]) -> str | None:
    """Return why a listing failed ``job_matches_query``, or None if it matches."""
    blob = _blob(job)
    role = str(query.get("role") or "").strip().lower()
    if role and not role_matches_job(job, role):
        return "role_title_mismatch"
    locations = [str(item) for item in (query.get("locations") or []) if str(item).strip()]
    if locations and not location_matches(
        requested=locations,
        location_text=job.location_text,
        country=job.country,
        work_arrangement=job.work_arrangement,
        radius_km=query.get("radius_km"),
    ):
        return "location_mismatch"
    keywords = [str(item) for item in (query.get("keywords") or []) if str(item).strip()]
    if keywords and not _contains_any(blob, keywords):
        return "keyword_mismatch"
    exclusions = [str(item) for item in (query.get("exclusions") or []) if str(item).strip()]
    if exclusions and _contains_any(blob, exclusions):
        return "excluded_term"
    companies = [
        str(item) for item in (query.get("company_preferences") or []) if str(item).strip()
    ]
    if companies and job.company_name and not _contains_any(job.company_name.lower(), companies):
        return "company_preference_mismatch"
    arrangements = [
        str(item).lower() for item in (query.get("work_arrangements") or []) if str(item).strip()
    ]
    if arrangements and job.work_arrangement and job.work_arrangement.lower() not in arrangements:
        return "work_arrangement_filter"
    contracts = [
        str(item).lower() for item in (query.get("contract_types") or []) if str(item).strip()
    ]
    if contracts and job.contract_type and job.contract_type.lower() not in contracts:
        return "contract_type_filter"
    salary_min = query.get("salary_min")
    if salary_min is not None and job.salary_max is not None and job.salary_max < int(salary_min):
        return "salary_below_minimum"
    published_within_days = query.get("published_within_days")
    if published_within_days and job.published_at is not None:
        cutoff = datetime.now(UTC) - timedelta(days=int(published_within_days))
        published = job.published_at
        if published.tzinfo is None:
            published = published.replace(tzinfo=UTC)
        if published < cutoff:
            return "published_too_old"
    return None


def summarize_query_exclusions(jobs: list[Job], query: dict[str, Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for job in jobs:
        reason = query_exclusion_reason(job, query)
        if reason:
            counts[reason] = counts.get(reason, 0) + 1
    return counts
