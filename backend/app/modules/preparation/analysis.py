"""Job-specific analysis for one preparation. Does not rescore matching."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.documents.evidence import map_requirements_to_evidence
from app.modules.jobs.analysis import get_current_requirements
from app.modules.jobs.models import Job
from app.modules.jobs.service import get_job
from app.modules.matching.models import JobMatch
from app.modules.matching.snapshot import job_snapshot, job_snapshot_payload, stable_hash
from app.modules.preparation.facts import collect_verified_evidence, skill_is_verified
from app.modules.profile.service import get_or_create_profile


def latest_match_for_job(db: Session, candidate_id: UUID, job_id: UUID) -> JobMatch | None:
    return db.scalar(
        select(JobMatch)
        .where(JobMatch.candidate_id == candidate_id, JobMatch.job_id == job_id)
        .order_by(JobMatch.created_at.desc(), JobMatch.id.desc())
    )


def job_facts_hash(job: Job, extraction_run, requirements) -> str:
    snapshot = job_snapshot(job, requirements, extraction_run)
    return stable_hash(job_snapshot_payload(snapshot))


def analyze_job_for_preparation(db: Session, job_id: UUID) -> dict[str, Any]:
    job = get_job(db, job_id)
    profile = get_or_create_profile(db)
    extraction, requirements = get_current_requirements(db, job.id)
    evidence = collect_verified_evidence(profile)
    requirement_map = map_requirements_to_evidence(requirements, evidence)
    match = latest_match_for_job(db, profile.id, job.id)
    gaps: list[str] = []
    supported: list[str] = []
    for item in requirement_map:
        name = str(item.get("requirement") or "")
        if skill_is_verified(name, profile, evidence):
            supported.append(name)
        elif name:
            gaps.append(name)
    snapshot = extraction.output_snapshot if extraction is not None else {}
    application_requirements = []
    if isinstance(snapshot, dict):
        raw = snapshot.get("application_requirements") or []
        if isinstance(raw, list):
            application_requirements = [str(item) for item in raw if str(item).strip()]
    fixture_label = None
    description = job.original_description or ""
    if "SYNTHETIC EVALUATION FIXTURE" in description:
        fixture_label = (
            "SYNTHETIC EVALUATION FIXTURE — not a real job opportunity. "
            "This listing exists only for controlled evaluation."
        )
    return {
        "job_id": str(job.id),
        "title": job.title,
        "company_name": job.company_name,
        "location_text": job.location_text,
        "original_description": job.original_description,
        "fixture_label": fixture_label,
        "extraction_run_id": str(extraction.id) if extraction is not None else None,
        "requirements": [
            {
                "name": item.name,
                "normalized_name": item.normalized_name,
                "requirement_type": item.requirement_type,
                "category": item.category,
            }
            for item in requirements
        ],
        "requirement_map": requirement_map,
        "supported_requirements": supported,
        "gaps": gaps,
        "application_requirements": application_requirements,
        "match": None
        if match is None
        else {
            "match_id": str(match.id),
            "overall_score": match.overall_score,
            "scoring_version": match.scoring_version,
            "strengths": match.strengths,
            "gaps": match.gaps,
            "missing_required_skills": match.missing_required_skills,
            "missing_preferred_skills": match.missing_preferred_skills,
            "unknowns": match.unknowns,
            "requirement_matches": match.requirement_matches,
            "score_disclaimer": match.score_disclaimer,
        },
        "job_snapshot_hash": job_facts_hash(job, extraction, requirements),
        "salary_listed": job.salary_min is not None or job.salary_max is not None,
    }
