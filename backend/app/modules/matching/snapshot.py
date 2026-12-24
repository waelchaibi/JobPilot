"""Build deterministic snapshots and hashes used by the matching engine."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.modules.jobs.models import ExtractionRun, Job, JobRequirement
from app.modules.matching.engine import (
    CandidateSkillFact,
    CandidateSnapshot,
    EducationFact,
    EvidenceFact,
    ExperienceFact,
    JobSnapshot,
    PreferenceFact,
    ProjectFact,
    RequirementFact,
)
from app.modules.profile.models import CandidateProfile


def stable_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _first_known(*values: Any) -> Any:
    for value in values:
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        if isinstance(value, list) and not value:
            continue
        return value
    return None


def candidate_snapshot(profile: CandidateProfile) -> CandidateSnapshot:
    prefs = profile.preferences
    return CandidateSnapshot(
        id=str(profile.id),
        location=profile.location,
        skills=tuple(
            CandidateSkillFact(
                id=str(skill.id),
                name=skill.name,
                normalized_name=skill.normalized_name,
                proficiency=skill.proficiency,
            )
            for skill in sorted(
                profile.skills, key=lambda item: (item.normalized_name, str(item.id))
            )
        ),
        experience=tuple(
            ExperienceFact(
                id=str(item.id),
                company=item.company,
                job_title=item.job_title,
                description=item.description,
            )
            for item in sorted(profile.experience, key=lambda item: str(item.id))
        ),
        education=tuple(
            EducationFact(
                id=str(item.id),
                institution=item.institution,
                degree=item.degree,
                field_of_study=item.field_of_study,
                description=item.description,
            )
            for item in sorted(profile.education, key=lambda item: str(item.id))
        ),
        projects=tuple(
            ProjectFact(
                id=str(item.id),
                name=item.name,
                description=item.description,
                technologies=tuple(item.technologies or []),
                outcomes=item.outcomes,
            )
            for item in sorted(profile.projects, key=lambda item: str(item.id))
        ),
        evidence=tuple(
            EvidenceFact(
                id=str(item.id),
                skill_id=str(item.skill_id) if item.skill_id else None,
                evidence_type=item.evidence_type,
                title=item.title,
                description=item.description,
                verified_by_candidate=item.verified_by_candidate,
            )
            for item in sorted(profile.evidence, key=lambda item: str(item.id))
        ),
        preferences=PreferenceFact(
            target_roles=tuple(prefs.target_roles or []),
            target_countries=tuple(prefs.target_countries or []),
            contract_types=tuple(prefs.contract_types or []),
            work_arrangements=tuple(prefs.work_arrangements or []),
            seniority_levels=tuple(prefs.seniority_levels or []),
            salary_min=prefs.salary_min,
            salary_max=prefs.salary_max,
            salary_currency=prefs.salary_currency,
            languages=tuple(prefs.languages or []),
        ),
    )


def profile_snapshot_payload(profile: CandidateProfile) -> dict[str, Any]:
    snapshot = candidate_snapshot(profile)
    prefs = profile.preferences
    return {
        "id": snapshot.id,
        "location": snapshot.location,
        "skills": [
            {
                "id": item.id,
                "name": item.name,
                "normalized_name": item.normalized_name,
                "proficiency": item.proficiency,
            }
            for item in snapshot.skills
        ],
        "experience": [
            {
                "id": item.id,
                "company": item.company,
                "job_title": item.job_title,
                "description": item.description,
            }
            for item in snapshot.experience
        ],
        "education": [
            {
                "id": item.id,
                "institution": item.institution,
                "degree": item.degree,
                "field_of_study": item.field_of_study,
                "description": item.description,
            }
            for item in snapshot.education
        ],
        "projects": [
            {
                "id": item.id,
                "name": item.name,
                "description": item.description,
                "technologies": list(item.technologies),
                "outcomes": item.outcomes,
            }
            for item in snapshot.projects
        ],
        "evidence": [
            {
                "id": item.id,
                "skill_id": item.skill_id,
                "evidence_type": item.evidence_type,
                "title": item.title,
                "description": item.description,
            }
            for item in snapshot.evidence
        ],
        "preferences": {
            "target_roles": list(snapshot.preferences.target_roles),
            "target_countries": list(snapshot.preferences.target_countries),
            "contract_types": list(snapshot.preferences.contract_types),
            "work_arrangements": list(snapshot.preferences.work_arrangements),
            "seniority_levels": list(snapshot.preferences.seniority_levels),
            "salary_min": snapshot.preferences.salary_min,
            "salary_max": snapshot.preferences.salary_max,
            "salary_currency": snapshot.preferences.salary_currency,
            "languages": list(snapshot.preferences.languages),
            "matching_weights": prefs.matching_weights,
        },
    }


def job_snapshot(
    job: Job,
    requirements: list[JobRequirement],
    extraction_run: ExtractionRun | None,
) -> JobSnapshot:
    extracted = (
        extraction_run.output_snapshot if extraction_run and extraction_run.output_snapshot else {}
    )
    languages = (
        _first_known(job.language_requirements, extracted.get("language_requirements")) or []
    )
    return JobSnapshot(
        id=str(job.id),
        title=_first_known(job.title, extracted.get("title")),
        country=_first_known(job.country, extracted.get("country")),
        location_text=_first_known(job.location_text, extracted.get("location_text")),
        work_arrangement=_first_known(job.work_arrangement, extracted.get("work_arrangement")),
        contract_type=_first_known(job.contract_type, extracted.get("contract_type")),
        seniority=_first_known(job.seniority, extracted.get("seniority")),
        salary_min=_first_known(job.salary_min, extracted.get("salary_min")),
        salary_max=_first_known(job.salary_max, extracted.get("salary_max")),
        salary_currency=_first_known(job.salary_currency, extracted.get("salary_currency")),
        salary_period=_first_known(job.salary_period, extracted.get("salary_period")),
        language_requirements=tuple(languages),
        requirements=tuple(
            RequirementFact(
                name=item.name,
                normalized_name=item.normalized_name,
                requirement_type=item.requirement_type,
                category=item.category,
                importance=item.importance,
                evidence_text=item.evidence_text,
                confidence=item.confidence,
            )
            for item in sorted(requirements, key=lambda row: (row.normalized_name, str(row.id)))
        ),
        description_hash=job.description_hash,
        extraction_run_id=str(extraction_run.id) if extraction_run is not None else None,
    )


def job_snapshot_payload(snapshot: JobSnapshot) -> dict[str, Any]:
    return {
        "id": snapshot.id,
        "title": snapshot.title,
        "country": snapshot.country,
        "location_text": snapshot.location_text,
        "work_arrangement": snapshot.work_arrangement,
        "contract_type": snapshot.contract_type,
        "seniority": snapshot.seniority,
        "salary_min": snapshot.salary_min,
        "salary_max": snapshot.salary_max,
        "salary_currency": snapshot.salary_currency,
        "salary_period": snapshot.salary_period,
        "language_requirements": list(snapshot.language_requirements),
        "requirements": [
            {
                "name": item.name,
                "normalized_name": item.normalized_name,
                "requirement_type": item.requirement_type,
                "category": item.category,
                "importance": item.importance,
            }
            for item in snapshot.requirements
        ],
        "description_hash": snapshot.description_hash,
        "extraction_run_id": snapshot.extraction_run_id,
    }
