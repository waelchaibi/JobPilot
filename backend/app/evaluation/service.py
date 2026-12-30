"""Dashboard queries against the evaluation database and run files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError
from app.evaluation.catalog import (
    JOBS,
    P0_CONTROLLED_RUN,
    PROFILES,
    catalog_manifest,
    job_uuid,
    profile_uuid,
)
from app.evaluation.dataset import seed_dataset, write_ground_truth_files
from app.evaluation.metrics import METRIC_DEFINITIONS
from app.evaluation.paths import evaluation_root
from app.evaluation.pdf import extract_pdf_text
from app.evaluation.runner import run_evaluation
from app.modules.jobs.analysis import get_current_requirements
from app.modules.jobs.models import Job
from app.modules.matching.models import JobMatch
from app.modules.matching.service import serialize_match
from app.modules.profile.models import CandidateProfile
from app.modules.profile.service import _profile_query


def _latest_run() -> dict[str, Any] | None:
    path = evaluation_root() / "runs" / "latest.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _judgements_path() -> Path:
    return evaluation_root() / "judgements.json"


def load_judgements() -> list[dict[str, Any]]:
    path = _judgements_path()
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def save_judgement(payload: dict[str, Any]) -> dict[str, Any]:
    rows = load_judgements()
    rows.append(payload)
    _judgements_path().write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    return payload


def overview() -> dict[str, Any]:
    write_ground_truth_files()
    latest = _latest_run()
    return {
        "dataset": catalog_manifest(),
        "p0": P0_CONTROLLED_RUN,
        "metric_definitions": METRIC_DEFINITIONS,
        "latest_run_id": None if latest is None else latest.get("run_id"),
        "latest_metrics": None if latest is None else latest.get("metrics"),
        "live_discovery_separate": True,
    }


def list_profiles() -> list[dict[str, Any]]:
    return [
        {
            "profile_key": item["profile_key"],
            "id": str(profile_uuid(item["profile_key"])),
            "full_name": item["full_name"],
            "role_family": item["role_family"],
            "seniority": item["seniority"],
            "cv_language": item["cv_language"],
            "cv_layout": item["cv_layout"],
            "synthetic": True,
        }
        for item in PROFILES
    ]


def get_profile_detail(db: Session, profile_key: str) -> dict[str, Any]:
    catalog = next((item for item in PROFILES if item["profile_key"] == profile_key), None)
    if catalog is None:
        raise AppError(404, "EVAL_PROFILE_NOT_FOUND", "The evaluation profile does not exist.")
    seed_dataset(db)
    profile = db.scalar(_profile_query().where(CandidateProfile.id == profile_uuid(profile_key)))
    pdf_path = evaluation_root() / "cvs" / f"{profile_key}.pdf"
    pdf_text = extract_pdf_text(pdf_path.read_bytes()) if pdf_path.is_file() else ""
    return {
        "catalog": catalog,
        "stored": None
        if profile is None
        else {
            "id": str(profile.id),
            "full_name": profile.full_name,
            "email": profile.email,
            "location": profile.location,
            "professional_summary": profile.professional_summary,
            "skills": [skill.name for skill in profile.skills],
            "experience": [
                {
                    "job_title": item.job_title,
                    "company": item.company,
                    "start_date": str(item.start_date) if item.start_date else None,
                    "end_date": str(item.end_date) if item.end_date else None,
                    "description": item.description,
                }
                for item in profile.experience
            ],
            "education": [
                {
                    "degree": item.degree,
                    "institution": item.institution,
                    "end_date": str(item.end_date) if item.end_date else None,
                    "description": item.description,
                }
                for item in profile.education
            ],
            "projects": [
                {
                    "name": item.name,
                    "technologies": item.technologies,
                    "description": item.description,
                }
                for item in profile.projects
            ],
        },
        "ground_truth": catalog,
        "cv_pdf_url": f"/api/v1/evaluation/profiles/{profile_key}/cv.pdf",
        "cv_text": pdf_text,
        "synthetic": True,
    }


def cv_pdf_bytes(profile_key: str) -> bytes:
    write_ground_truth_files()
    path = evaluation_root() / "cvs" / f"{profile_key}.pdf"
    if not path.is_file():
        raise AppError(404, "EVAL_CV_NOT_FOUND", "The synthetic CV was not found.")
    return path.read_bytes()


def cv_preview_png(profile_key: str) -> bytes:
    """Render the first page of a synthetic CV for dashboard inspection."""
    import shutil
    import subprocess
    import tempfile

    pdf_bytes = cv_pdf_bytes(profile_key)
    renderer = shutil.which("pdftoppm")
    if renderer is None:
        raise AppError(503, "EVAL_CV_PREVIEW_UNAVAILABLE", "PDF preview requires pdftoppm.")
    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = Path(tmp) / f"{profile_key}.pdf"
        prefix = Path(tmp) / profile_key
        pdf_path.write_bytes(pdf_bytes)
        subprocess.run(
            [renderer, "-png", "-r", "120", "-f", "1", "-l", "1", str(pdf_path), str(prefix)],
            check=True,
            capture_output=True,
        )
        png_path = Path(f"{prefix}-1.png")
        if not png_path.is_file():
            raise AppError(
                500,
                "EVAL_CV_PREVIEW_FAILED",
                "The synthetic CV preview could not be rendered.",
            )
        return png_path.read_bytes()


def list_jobs() -> list[dict[str, Any]]:
    return [
        {
            "job_key": item["job_key"],
            "id": str(job_uuid(item["job_key"])),
            "title": item["title"],
            "company_name": item["company_name"],
            "location_text": item["location_text"],
            "seniority": item["seniority"],
            "contract_type": item["contract_type"],
            "synthetic": True,
            "not_a_real_opportunity": True,
            "fixture_label": item["fixture_label"],
            "coverage_tags": item["coverage_tags"],
        }
        for item in JOBS
    ]


def get_job_detail(db: Session, job_key: str) -> dict[str, Any]:
    catalog = next((item for item in JOBS if item["job_key"] == job_key), None)
    if catalog is None:
        raise AppError(404, "EVAL_JOB_NOT_FOUND", "The evaluation job does not exist.")
    seed_dataset(db)
    job = db.get(Job, job_uuid(job_key))
    requirements = []
    if job is not None:
        _, rows = get_current_requirements(db, job.id)
        requirements = [
            {
                "name": item.name,
                "requirement_type": item.requirement_type,
                "category": item.category,
                "evidence_text": item.evidence_text,
            }
            for item in rows
        ]
    return {
        "catalog": catalog,
        "extracted_requirements": requirements,
        "synthetic": True,
        "not_a_real_opportunity": True,
        "fixture_label": catalog["fixture_label"],
    }


def get_match_detail(db: Session, profile_key: str, job_key: str) -> dict[str, Any]:
    match = (
        db.query(JobMatch)
        .options(selectinload(JobMatch.job))
        .filter(
            JobMatch.candidate_id == profile_uuid(profile_key),
            JobMatch.job_id == job_uuid(job_key),
        )
        .order_by(JobMatch.created_at.desc())
        .first()
    )
    if match is None:
        raise AppError(404, "EVAL_MATCH_NOT_FOUND", "Run the evaluation before inspecting a match.")
    payload = serialize_match(match).model_dump(mode="json")
    job = next(item for item in JOBS if item["job_key"] == job_key)
    payload["job_key"] = job_key
    payload["profile_key"] = profile_key
    payload["fixture_label"] = job["fixture_label"]
    payload["not_a_real_opportunity"] = True
    payload["requirement_groups"] = _group_requirements(payload.get("requirement_matches") or [])
    return payload


def _group_requirements(matches: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    groups = {
        "matched": [],
        "related": [],
        "missing": [],
        "uncertain": [],
        "insufficient_evidence": [],
    }
    mapping = {
        "verified_match": "matched",
        "related_partial": "related",
        "confirmed_missing": "missing",
        "unverified_potential_match": "uncertain",
        "insufficient_evidence": "insufficient_evidence",
    }
    for item in matches:
        groups[mapping.get(str(item.get("skill_status") or ""), "uncertain")].append(item)
    return groups


def compare_candidates(db: Session, job_key: str, profile_keys: list[str]) -> dict[str, Any]:
    items = [get_match_detail(db, key, job_key) for key in profile_keys]
    return {"job_key": job_key, "candidates": items, "not_a_real_opportunity": True}


def compare_rankings(profile_keys: list[str]) -> dict[str, Any]:
    latest = _latest_run()
    if latest is None:
        raise AppError(404, "EVAL_RUN_NOT_FOUND", "Run the evaluation before comparing rankings.")
    rankings = {}
    for key in profile_keys:
        rows = [item for item in latest["matches"] if item["profile_id"] == key]
        rows.sort(key=lambda item: item.get("rank") or 999)
        rankings[key] = rows
    return {"dataset_version": latest["dataset_version"], "rankings": rankings}


def export_latest() -> dict[str, Any]:
    latest = _latest_run()
    if latest is None:
        raise AppError(404, "EVAL_RUN_NOT_FOUND", "No evaluation run is available to export.")
    return {
        "dataset_version": latest["dataset_version"],
        "run_id": latest["run_id"],
        "execution_date": latest["execution_date"],
        "matching_engine_version": latest["matching_engine_version"],
        "model_provider_config": latest["model_provider_config"],
        "results": [
            {
                "dataset_version": item["dataset_version"],
                "profile_id": item["profile_id"],
                "job_id": item["job_id"],
                "score": item["score"],
                "recommendation": item["recommendation"],
                "matching_engine_version": item["matching_engine_version"],
                "execution_date": item["execution_date"],
                "model_provider_config": item["model_provider_config"],
                "explanation": item["explanation"],
            }
            for item in latest["matches"]
        ],
        "metrics": latest["metrics"],
        "metric_definitions": latest["metric_definitions"],
        "judgements": load_judgements(),
    }


def start_run(db: Session) -> dict[str, Any]:
    return run_evaluation(db)
