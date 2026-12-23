"""Market intelligence from observed search results. Estimates stay labeled."""

from __future__ import annotations

from collections import Counter
from typing import Any

from sqlalchemy.orm import Session

from app.modules.jobs.analysis import get_current_requirements
from app.modules.jobs.models import Job
from app.modules.search.filters import is_junior_listing
from app.modules.search.normalize import plain_text

SKILL_HINTS = (
    "python",
    "sql",
    "pytorch",
    "tensorflow",
    "machine learning",
    "llm",
    "nlp",
    "spark",
    "airflow",
    "kubernetes",
    "aws",
    "docker",
    "rag",
)


def _observed_skills(db: Session, jobs: list[Job]) -> list[dict[str, Any]]:
    counts: Counter[str] = Counter()
    extracted = 0
    for job in jobs:
        _run, requirements = get_current_requirements(db, job.id)
        names = [item.normalized_name for item in requirements if item.category == "technical"]
        if names:
            extracted += 1
            counts.update(names)
            continue
        blob = plain_text(job.original_description).lower()
        for hint in SKILL_HINTS:
            if hint in blob:
                counts[hint] += 1
    return [
        {"name": name, "count": count, "source": "extracted" if extracted else "observed_text"}
        for name, count in counts.most_common(12)
    ]


def build_market_report(
    db: Session,
    *,
    query: dict[str, Any],
    jobs: list[Job],
    source_rows: list[dict[str, Any]],
    discovered_count: int,
    duplicate_count: int,
) -> dict[str, Any]:
    companies = Counter(job.company_name for job in jobs if job.company_name)
    locations = Counter((job.location_text or job.country or "unknown") for job in jobs)
    seniority = Counter((job.seniority or "unknown") for job in jobs)
    arrangements = Counter((job.work_arrangement or "unknown") for job in jobs)
    salaries = [
        job.salary_min or job.salary_max
        for job in jobs
        if job.salary_min is not None or job.salary_max is not None
    ]
    junior_count = sum(1 for job in jobs if is_junior_listing(job))
    succeeded = [row for row in source_rows if row.get("status") == "succeeded"]
    failed = [row for row in source_rows if row.get("status") == "failed"]
    unavailable = [row for row in source_rows if row.get("status") in {"unavailable", "skipped"}]
    observed = {
        "result_count": len(jobs),
        "discovered_count": discovered_count,
        "duplicates_removed": duplicate_count,
        "junior_or_graduate_listings": junior_count,
        "companies": [{"name": name, "count": count} for name, count in companies.most_common(10)],
        "locations": [{"name": name, "count": count} for name, count in locations.most_common(10)],
        "seniority": [{"name": name, "count": count} for name, count in seniority.most_common()],
        "work_arrangements": [
            {"name": name, "count": count} for name, count in arrangements.most_common()
        ],
        "skills": _observed_skills(db, jobs),
        "salary_sample_size": len(salaries),
        "salary_observed_min": min(salaries) if salaries else None,
        "salary_observed_max": max(salaries) if salaries else None,
    }
    estimates = []
    if salaries:
        estimates.append(
            {
                "label": "estimate",
                "kind": "salary_range",
                "text": (
                    "Observed listed salaries in this result set range from "
                    f"{min(salaries)} to {max(salaries)}. This is not a market-wide salary survey."
                ),
            }
        )
    else:
        estimates.append(
            {
                "label": "estimate",
                "kind": "salary_range",
                "text": "No salaries were listed in this result set. Salary remains unknown.",
            }
        )
    recommendations = []
    if junior_count:
        recommendations.append(
            "Several listings look junior, graduate, or entry-level. "
            "Review those first if that is the target."
        )
    if failed:
        recommendations.append(
            "One or more sources failed. Re-run the search later rather than "
            "treating this as complete coverage."
        )
    if not jobs:
        recommendations.append(
            "No listings matched the current filters. Broaden keywords or locations, "
            "or check source status."
        )
    else:
        recommendations.append(
            "Use match explanations to decide what to shortlist. "
            "Scores are not hiring probabilities."
        )
    return {
        "query": query,
        "coverage": {
            "sources_queried": len(source_rows),
            "sources_succeeded": len(succeeded),
            "sources_failed": len(failed),
            "sources_unavailable": len(unavailable),
            "sources": source_rows,
        },
        "observed": observed,
        "estimates": estimates,
        "recommendations": recommendations,
        "recommendation_disclaimer": (
            "Recommendations are separate from observed listing data and are not hiring advice."
        ),
        "score_disclaimer": (
            "Match scores are a prioritization aid. "
            "They are not a probability of interview, hiring, or success."
        ),
    }
