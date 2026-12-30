"""Load synthetic profiles and jobs, and write ground-truth JSON plus CV PDFs."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.evaluation import EVAL_SOURCE_NAME
from app.evaluation.catalog import JOBS, PROFILES, catalog_manifest, job_uuid, profile_uuid
from app.evaluation.ids import eval_uuid
from app.evaluation.paths import evaluation_root
from app.evaluation.pdf import render_cv_pdf
from app.modules.jobs.canonicalize import hash_description
from app.modules.jobs.models import Job
from app.modules.profile.models import (
    CandidateEvidence,
    CandidatePreferences,
    CandidateProfile,
    CandidateSkill,
    Education,
    Experience,
    Project,
)
from app.modules.profile.schemas import normalize_skill_name
from app.modules.sources.models import JobSource


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    return date.fromisoformat(value)


def write_ground_truth_files() -> Path:
    root = evaluation_root()
    truth = root / "ground_truth"
    (truth / "profiles").mkdir(parents=True, exist_ok=True)
    (truth / "jobs").mkdir(parents=True, exist_ok=True)
    (truth / "manifest.json").write_text(
        json.dumps(catalog_manifest(), indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
    )
    for profile in PROFILES:
        payload = dict(profile)
        payload["id"] = str(profile_uuid(profile["profile_key"]))
        payload["synthetic"] = True
        (truth / "profiles" / f"{profile['profile_key']}.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
        )
        pdf = render_cv_pdf(profile)
        (root / "cvs" / f"{profile['profile_key']}.pdf").write_bytes(pdf)
    for job in JOBS:
        payload = dict(job)
        payload["id"] = str(job_uuid(job["job_key"]))
        (truth / "jobs" / f"{job['job_key']}.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
        )
    return root


def ensure_eval_source(db: Session) -> JobSource:
    source = db.query(JobSource).filter(JobSource.name == EVAL_SOURCE_NAME).one_or_none()
    if source is None:
        source = JobSource(
            id=eval_uuid("source", EVAL_SOURCE_NAME),
            name=EVAL_SOURCE_NAME,
            source_type="manual",
            enabled=False,
            configuration={"evaluation_fixture": True, "live_discovery": False},
        )
        db.add(source)
        db.flush()
    return source


def load_profile(db: Session, profile: dict[str, Any]) -> CandidateProfile:
    profile_id = profile_uuid(profile["profile_key"])
    existing = db.get(CandidateProfile, profile_id)
    if existing is not None:
        return existing
    row = CandidateProfile(
        id=profile_id,
        full_name=profile["full_name"],
        email=profile["email"],
        phone=profile["phone"],
        location=profile["location"],
        professional_summary=profile["professional_summary"],
    )
    prefs = profile["preferences"]
    row.preferences = CandidatePreferences(
        id=eval_uuid("preferences", profile["profile_key"]),
        target_roles=prefs["target_roles"],
        target_countries=prefs["target_countries"],
        contract_types=prefs["contract_types"],
        work_arrangements=prefs["work_arrangements"],
        seniority_levels=prefs["seniority_levels"],
        salary_min=prefs.get("salary_min"),
        salary_max=prefs.get("salary_max"),
        salary_currency=prefs.get("salary_currency"),
        languages=prefs["languages"],
    )
    skill_ids: dict[str, Any] = {}
    for skill in profile["skills"]:
        skill_id = eval_uuid("skill", f"{profile['profile_key']}:{skill['name']}")
        skill_ids[skill["name"]] = skill_id
        row.skills.append(
            CandidateSkill(
                id=skill_id,
                name=skill["name"],
                normalized_name=normalize_skill_name(skill["name"]),
                proficiency=skill.get("proficiency"),
                experience_level=skill.get("experience_level"),
            )
        )
    for index, item in enumerate(profile["experience"]):
        row.experience.append(
            Experience(
                id=eval_uuid("experience", f"{profile['profile_key']}:{index}"),
                company=item.get("company"),
                job_title=item.get("job_title"),
                location=item.get("location"),
                start_date=_parse_date(item.get("start_date")),
                end_date=_parse_date(item.get("end_date")),
                description=item.get("description"),
            )
        )
    for index, item in enumerate(profile["education"]):
        row.education.append(
            Education(
                id=eval_uuid("education", f"{profile['profile_key']}:{index}"),
                institution=item.get("institution"),
                degree=item.get("degree"),
                field_of_study=item.get("field_of_study"),
                start_date=_parse_date(item.get("start_date")),
                end_date=_parse_date(item.get("end_date")),
                description=item.get("description"),
            )
        )
    for index, item in enumerate(profile["projects"]):
        row.projects.append(
            Project(
                id=eval_uuid("project", f"{profile['profile_key']}:{index}"),
                name=item.get("name"),
                description=item.get("description"),
                technologies=item.get("technologies") or [],
                outcomes=item.get("outcomes"),
            )
        )
    db.add(row)
    db.flush()
    for index, item in enumerate(profile.get("evidence") or []):
        row.evidence.append(
            CandidateEvidence(
                id=eval_uuid("evidence", f"{profile['profile_key']}:{index}"),
                skill_id=skill_ids.get(item.get("skill_name")),
                evidence_type=item["evidence_type"],
                title=item["title"],
                description=item.get("description"),
                verified_by_candidate=True,
            )
        )
    for index, item in enumerate(profile.get("certifications") or []):
        row.evidence.append(
            CandidateEvidence(
                id=eval_uuid("certification", f"{profile['profile_key']}:{index}"),
                skill_id=None,
                evidence_type="certification",
                title=item["title"],
                description=item.get("description"),
                verified_by_candidate=True,
            )
        )
    db.flush()
    return row


def load_job(db: Session, job: dict[str, Any], source: JobSource) -> Job:
    job_id = job_uuid(job["job_key"])
    existing = db.get(Job, job_id)
    if existing is not None:
        return existing
    row = Job(
        id=job_id,
        source_id=source.id,
        external_id=job["external_id"],
        canonical_url=job["canonical_url"],
        title=job["title"],
        company_name=job["company_name"],
        location_text=job["location_text"],
        country=job.get("country"),
        work_arrangement=job.get("work_arrangement"),
        contract_type=job.get("contract_type"),
        seniority=job.get("seniority"),
        salary_min=job.get("salary_min"),
        salary_max=job.get("salary_max"),
        salary_currency=job.get("salary_currency"),
        salary_period=job.get("salary_period"),
        language_requirements=job.get("language_requirements") or [],
        original_description=job["original_description"],
        description_hash=hash_description(job["original_description"]),
        source_metadata={
            "synthetic": True,
            "evaluation_fixture": True,
            "not_a_real_opportunity": True,
            "fixture_label": job["fixture_label"],
            "job_key": job["job_key"],
            "live_discovery": False,
            "coverage_tags": job.get("coverage_tags") or [],
        },
        status="new",
    )
    db.add(row)
    db.flush()
    return row


def seed_dataset(db: Session) -> dict[str, Any]:
    write_ground_truth_files()
    source = ensure_eval_source(db)
    profiles = [load_profile(db, profile) for profile in PROFILES]
    jobs = [load_job(db, job, source) for job in JOBS]
    db.commit()
    return {
        "dataset_version": catalog_manifest()["dataset_version"],
        "profiles": len(profiles),
        "jobs": len(jobs),
    }
