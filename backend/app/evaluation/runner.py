"""Run extraction and matching for every synthetic profile on the shared job set."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.orm import Session, selectinload

from app.ai.extraction.schema import EXTRACTION_SCHEMA_VERSION
from app.ai.extraction.service import extract_job_requirements
from app.ai.prompts.loader import EXTRACT_JOB_PROMPT_NAME, EXTRACT_JOB_PROMPT_VERSION
from app.ai.providers.factory import get_llm_provider
from app.config import get_settings
from app.evaluation import DATASET_VERSION, EVALUATION_ENGINE_LABEL
from app.evaluation.catalog import JOBS, LABELLED_STATUS_PROBES, PROFILES, job_uuid, profile_uuid
from app.evaluation.dataset import seed_dataset, write_ground_truth_files
from app.evaluation.metrics import (
    METRIC_DEFINITIONS,
    labelled_status_accuracy,
    requirement_recall_precision,
    skill_recall_precision,
    status_bucket,
)
from app.evaluation.paths import evaluation_root
from app.evaluation.pdf import extract_pdf_text, render_cv_pdf
from app.modules.documents.models import Document
from app.modules.documents.storage import extract_text
from app.modules.jobs.analysis import EXTRACTION_VERSION, get_current_requirements
from app.modules.jobs.models import ExtractionRun, Job, JobRequirement
from app.modules.matching.engine import SCORING_VERSION, score_match
from app.modules.matching.models import JobMatch
from app.modules.matching.snapshot import (
    candidate_snapshot,
    job_snapshot,
    job_snapshot_payload,
    profile_snapshot_payload,
    stable_hash,
)
from app.modules.matching.weights import DEFAULT_WEIGHTS, normalize_weights
from app.modules.profile.cv import extract_cv_facts
from app.modules.profile.models import CandidateProfile


def _now() -> datetime:
    return datetime.now(UTC)


def _profile_query(db: Session, profile_id: UUID) -> CandidateProfile:
    return (
        db.query(CandidateProfile)
        .options(
            selectinload(CandidateProfile.preferences),
            selectinload(CandidateProfile.skills),
            selectinload(CandidateProfile.evidence),
            selectinload(CandidateProfile.experience),
            selectinload(CandidateProfile.education),
            selectinload(CandidateProfile.projects),
        )
        .filter(CandidateProfile.id == profile_id)
        .one()
    )


def _extract_job(db: Session, job: Job) -> ExtractionRun:
    existing = (
        db.query(ExtractionRun)
        .filter(ExtractionRun.job_id == job.id, ExtractionRun.status == "succeeded")
        .order_by(ExtractionRun.completed_at.desc())
        .first()
    )
    if existing is not None:
        return existing
    provider = get_llm_provider()
    run = ExtractionRun(
        job_id=job.id,
        status="running",
        trigger_type="evaluation",
        prompt_name=EXTRACT_JOB_PROMPT_NAME,
        prompt_version=EXTRACT_JOB_PROMPT_VERSION,
        schema_version=EXTRACTION_SCHEMA_VERSION,
        input_content_hash=job.description_hash,
        started_at=_now(),
        usage_metadata={},
    )
    db.add(run)
    db.flush()
    result, metadata = extract_job_requirements(provider, job.original_description)
    for item in result.requirements:
        db.add(
            JobRequirement(
                job_id=job.id,
                extraction_run_id=run.id,
                name=item.name,
                normalized_name=item.normalized_name or " ".join(item.name.lower().split()),
                requirement_type=item.requirement_type,
                category=item.category,
                importance=item.importance,
                evidence_text=item.evidence_text,
                confidence=item.confidence,
                extraction_version=EXTRACTION_VERSION,
            )
        )
    run.status = "succeeded"
    run.provider = metadata["provider"]
    run.model_name = metadata["model_name"]
    run.model_version = metadata["model_version"]
    run.output_snapshot = result.model_dump()
    run.usage_metadata = metadata["usage"]
    run.completed_at = _now()
    db.flush()
    return run


def persist_eval_match(db: Session, profile: CandidateProfile, job: Job) -> JobMatch:
    extraction_run, requirements = get_current_requirements(db, job.id)
    candidate = candidate_snapshot(profile)
    snapshot = job_snapshot(job, requirements, extraction_run)
    weights = normalize_weights(DEFAULT_WEIGHTS)
    result = score_match(candidate, snapshot, weights)
    match = JobMatch(
        job_id=job.id,
        candidate_id=profile.id,
        overall_score=result.overall_score,
        coverage=result.coverage,
        score_breakdown=result.score_breakdown,
        strengths=result.strengths,
        gaps=result.gaps,
        unknowns=result.unknowns,
        concerns=result.concerns,
        missing_required_skills=result.missing_required_skills,
        missing_preferred_skills=result.missing_preferred_skills,
        requirement_matches=result.requirement_matches,
        evidence_refs=result.evidence_refs,
        recommendation=result.recommendation,
        scoring_version=result.scoring_version,
        profile_snapshot_version=stable_hash(profile_snapshot_payload(profile)),
        job_snapshot_version=stable_hash(job_snapshot_payload(snapshot)),
        weights_snapshot=result.weights,
        score_disclaimer=result.score_disclaimer,
    )
    db.add(match)
    db.flush()
    return match


def _cv_extraction_for_profile(
    db: Session, profile_row: dict[str, Any], candidate: CandidateProfile
) -> dict[str, Any]:
    pdf = render_cv_pdf(profile_row)
    text = extract_text(pdf, "application/pdf") or extract_pdf_text(pdf)
    document = (
        db.query(Document)
        .filter(
            Document.candidate_id == candidate.id,
            Document.family_id == candidate.id,
            Document.version == 1,
        )
        .one_or_none()
    )
    if document is None:
        document = Document(
            candidate_id=candidate.id,
            family_id=candidate.id,
            document_type="base_cv",
            title=f"Synthetic CV {profile_row['profile_key']}",
            storage_key=f"eval-{profile_row['profile_key']}.pdf",
            mime_type="application/pdf",
            original_filename=f"{profile_row['profile_key']}.pdf",
            size_bytes=len(pdf),
            version=1,
            generated_by_ai=False,
            approval_status="uploaded",
            extracted_text=text,
        )
        db.add(document)
        db.flush()
    else:
        document.extracted_text = text
        db.flush()
    result, metadata = extract_cv_facts(document)
    extracted_skills = result.combined_skills()
    truth_skills = [skill["name"] for skill in profile_row["skills"]]
    metrics = skill_recall_precision(extracted_skills, truth_skills)
    metrics["cv_name_match"] = 1.0 if (result.full_name or "") == profile_row["full_name"] else 0.0
    return {
        "profile_key": profile_row["profile_key"],
        "profile_id": str(candidate.id),
        "extracted": result.model_dump(),
        "pdf_text_excerpt": (text or "")[:1500],
        "provider": metadata,
        "metrics": metrics,
    }


def run_evaluation(db: Session) -> dict[str, Any]:
    write_ground_truth_files()
    seed_dataset(db)
    settings = get_settings()
    provider_name = settings.resolved_ai_provider()
    model_name = settings.resolved_ai_model(provider_name)
    executed_at = _now().isoformat()
    run_id = str(uuid4())

    jobs = [db.get(Job, job_uuid(item["job_key"])) for item in JOBS]
    jobs = [job for job in jobs if job is not None]
    extraction_reports = []
    for job_row, job in zip(JOBS, jobs, strict=True):
        run = _extract_job(db, job)
        extracted_names = [
            item.name
            for item in db.query(JobRequirement).filter(JobRequirement.extraction_run_id == run.id)
        ]
        truth_names = [item["name"] for item in job_row["requirements_ground_truth"]]
        extraction_reports.append(
            {
                "job_key": job_row["job_key"],
                "job_id": str(job.id),
                "extracted_requirements": extracted_names,
                "ground_truth_requirements": truth_names,
                "metrics": requirement_recall_precision(extracted_names, truth_names),
                "provider": run.provider,
                "model_name": run.model_name,
            }
        )

    cv_reports = []
    match_rows = []
    status_totals = {
        "verified_match_count": 0,
        "related_partial_count": 0,
        "confirmed_missing_count": 0,
        "unverified_potential_count": 0,
        "insufficient_evidence_count": 0,
    }
    recommendations: dict[str, int] = {}
    observed_status: dict[tuple[str, str, str], str] = {}

    for profile_row in PROFILES:
        candidate = _profile_query(db, profile_uuid(profile_row["profile_key"]))
        cv_reports.append(_cv_extraction_for_profile(db, profile_row, candidate))
        ranked = []
        for job_row, job in zip(JOBS, jobs, strict=True):
            match = persist_eval_match(db, candidate, job)
            buckets = status_bucket(list(match.requirement_matches or []), None)
            if match.overall_score is None:
                buckets["insufficient_evidence_count"] += 1
            for key, value in buckets.items():
                status_totals[key] += value
            recommendations[match.recommendation] = recommendations.get(match.recommendation, 0) + 1
            for item in match.requirement_matches or []:
                observed_status[
                    (
                        profile_row["profile_key"],
                        job_row["job_key"],
                        str(item.get("original_wording") or item.get("canonical_skill") or ""),
                    )
                ] = str(item.get("skill_status") or "")
            explanation = {
                "strengths": match.strengths,
                "gaps": match.gaps,
                "unknowns": match.unknowns,
                "concerns": match.concerns,
                "requirement_matches": match.requirement_matches,
                "missing_required_skills": match.missing_required_skills,
                "missing_preferred_skills": match.missing_preferred_skills,
            }
            row = {
                "dataset_version": DATASET_VERSION,
                "profile_id": profile_row["profile_key"],
                "profile_uuid": str(candidate.id),
                "job_id": job_row["job_key"],
                "job_uuid": str(job.id),
                "model_provider_config": {
                    "provider": provider_name,
                    "model": model_name,
                },
                "matching_engine_version": SCORING_VERSION,
                "evaluation_engine": EVALUATION_ENGINE_LABEL,
                "execution_date": executed_at,
                "score": match.overall_score,
                "recommendation": match.recommendation,
                "coverage": match.coverage,
                "explanation": explanation,
                "match_id": str(match.id),
            }
            match_rows.append(row)
            ranked.append(row)
        ranked.sort(key=lambda item: (-(item["score"] or -1), item["job_id"]))
        for index, item in enumerate(ranked, start=1):
            item["rank"] = index

    probe_rows = []
    for probe in LABELLED_STATUS_PROBES:
        observed = None
        for (profile_key, job_key, wording), status in observed_status.items():
            if (
                profile_key == probe["profile_key"]
                and job_key == probe["job_key"]
                and wording.lower() == probe["requirement"].lower()
            ):
                observed = status
                break
        probe_rows.append({**probe, "observed_skill_status": observed})

    cv_recalls = [
        item["metrics"]["cv_skill_recall"]
        for item in cv_reports
        if item["metrics"]["cv_skill_recall"] is not None
    ]
    req_recalls = [
        item["metrics"]["requirement_recall"]
        for item in extraction_reports
        if item["metrics"].get("requirement_recall") is not None
    ]
    report = {
        "run_id": run_id,
        "dataset_version": DATASET_VERSION,
        "execution_date": executed_at,
        "matching_engine_version": SCORING_VERSION,
        "evaluation_engine": EVALUATION_ENGINE_LABEL,
        "model_provider_config": {"provider": provider_name, "model": model_name},
        "metric_definitions": METRIC_DEFINITIONS,
        "metrics": {
            "cv_skill_recall_mean": (
                round(sum(cv_recalls) / len(cv_recalls), 4) if cv_recalls else None
            ),
            "requirement_recall_mean": (
                round(sum(req_recalls) / len(req_recalls), 4) if req_recalls else None
            ),
            **labelled_status_accuracy(probe_rows),
            **status_totals,
            "recommendation_distribution": recommendations,
        },
        "cv_extraction": cv_reports,
        "requirement_extraction": extraction_reports,
        "labelled_status_probes": probe_rows,
        "matches": match_rows,
        "limitations_measured": [
            "Fixture job extraction recovers only skills named in the local pattern list.",
            (
                "Europe/EMEA and worldwide Remote job listings are included "
                "so geography behaviour can be inspected."
            ),
            (
                "Unknown and insufficient-evidence statuses are counted "
                "separately from confirmed missing skills."
            ),
        ],
    }
    db.commit()
    path = evaluation_root() / "runs" / f"{run_id}.json"
    path.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    latest = evaluation_root() / "runs" / "latest.json"
    latest.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    return report
