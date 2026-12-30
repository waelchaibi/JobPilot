"""Market intelligence from observed search results. Estimates stay labeled."""

from __future__ import annotations

from collections import Counter
from typing import Any

from sqlalchemy.orm import Session

from app.modules.jobs.analysis import get_current_requirements
from app.modules.jobs.models import Job
from app.modules.profile.service import get_or_create_profile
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
    sources: dict[str, str] = {}
    for job in jobs:
        _run, requirements = get_current_requirements(db, job.id)
        names = [item.normalized_name for item in requirements if item.category == "technical"]
        if names:
            counts.update(names)
            for name in names:
                sources[name] = "extracted"
            continue
        blob = plain_text(job.original_description).lower()
        for hint in SKILL_HINTS:
            if hint in blob:
                counts[hint] += 1
                sources.setdefault(hint, "observed_text")
    return [
        {"name": name, "count": count, "source": sources.get(name, "observed_text")}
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
    analyzed_count: int = 0,
) -> dict[str, Any]:
    companies = Counter(job.company_name for job in jobs if job.company_name)
    locations = Counter((job.location_text or job.country or "unknown") for job in jobs)
    countries = Counter((job.country or "unknown") for job in jobs)
    seniority = Counter((job.seniority or "unknown") for job in jobs)
    arrangements = Counter((job.work_arrangement or "unknown") for job in jobs)
    salaries: list[int] = []
    salary_jobs = 0
    for job in jobs:
        amounts = [
            amount
            for amount in (job.salary_min, job.salary_max)
            if amount is not None and amount > 0
        ]
        if amounts:
            salary_jobs += 1
            salaries.extend(amounts)
    junior_count = sum(1 for job in jobs if is_junior_listing(job))
    reused = [
        row
        for row in source_rows
        if row.get("error_code") == "RATE_LIMITED" or row.get("status") == "reused"
    ]
    succeeded = [
        row
        for row in source_rows
        if row.get("status") in {"succeeded", "reused"}
        and row.get("error_code") != "RATE_LIMITED"
    ]
    failed = [row for row in source_rows if row.get("status") == "failed"]
    unavailable = [row for row in source_rows if row.get("status") in {"unavailable", "skipped"}]
    observed = {
        "result_count": len(jobs),
        "discovered_count": discovered_count,
        "analyzed_count": analyzed_count,
        "duplicates_removed": duplicate_count,
        "junior_or_graduate_listings": junior_count,
        "companies": [{"name": name, "count": count} for name, count in companies.most_common(10)],
        "locations": [{"name": name, "count": count} for name, count in locations.most_common(10)],
        "countries": [{"name": name, "count": count} for name, count in countries.most_common()],
        "seniority": [{"name": name, "count": count} for name, count in seniority.most_common()],
        "work_arrangements": [
            {"name": name, "count": count} for name, count in arrangements.most_common()
        ],
        "skills": _observed_skills(db, jobs),
        "salary_sample_size": salary_jobs,
        "salary_coverage_count": salary_jobs,
        "salary_unknown_count": max(0, len(jobs) - salary_jobs),
        "salary_observed_min": min(salaries) if salaries else None,
        "salary_observed_max": max(salaries) if salaries else None,
    }
    profile = get_or_create_profile(db)
    profile_skills = {skill.normalized_name for skill in profile.skills}
    candidate_insights = []
    for skill in observed["skills"][:5]:
        name = str(skill["name"])
        recorded = name in profile_skills
        candidate_insights.append(
            f"{name} appears in {skill['count']} ranked listings and is "
            f"{'recorded' if recorded else 'not recorded'} on the candidate profile."
        )
    if not candidate_insights:
        candidate_insights.append(
            "No explicit skill mentions were observed in the ranked listings."
        )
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
            "sources_fresh": len(succeeded),
            "sources_succeeded": len(succeeded),
            "sources_reused": len(reused),
            "sources_failed": len(failed),
            "sources_unavailable": len(unavailable),
            "sources": source_rows,
        },
        "observed": observed,
        "estimates": estimates,
        "candidate_insights": candidate_insights,
        "recommendations": recommendations,
        "recommendation_disclaimer": (
            "Recommendations are separate from observed listing data and are not hiring advice."
        ),
        "score_disclaimer": (
            "Match scores are a prioritization aid. "
            "They are not a probability of interview, hiring, or success."
        ),
    }
