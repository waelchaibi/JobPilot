#!/usr/bin/env python3
"""Live proof for phase 3 matching fixes (isolated snapshots only)."""

from __future__ import annotations

import sys

from app.ai.extraction.refine import refine_job_requirements
from app.ai.extraction.schema import ExtractedRequirement, JobExtractionResult
from app.modules.jobs.models import Job
from app.modules.matching.engine import (
    CandidateSkillFact,
    CandidateSnapshot,
    ExperienceFact,
    JobSnapshot,
    PreferenceFact,
    RequirementFact,
    score_match,
)
from app.modules.search.locations import classify_remote_eligibility
from app.modules.search.ranking import adjust_recommendation


def _snap() -> CandidateSnapshot:
    return CandidateSnapshot(
        id="proof-candidate",
        location="Montpellier, France",
        skills=(CandidateSkillFact("s1", "Python", "python", None),),
        experience=(
            ExperienceFact(
                "e1",
                "Co",
                "AI & ML Engineer",
                "Weekly reporting only; no stack listed.",
            ),
        ),
        education=(),
        projects=(),
        evidence=(),
        preferences=PreferenceFact(target_countries=("FR",)),
    )


def main() -> int:
    errors: list[str] = []

    ai = score_match(
        _snap(),
        JobSnapshot(
            id="j1",
            title="Role",
            country="FR",
            location_text="Paris",
            work_arrangement="on-site",
            contract_type="cdi",
            seniority="junior",
            salary_min=None,
            salary_max=None,
            salary_currency=None,
            salary_period=None,
            language_requirements=(),
            requirements=(RequirementFact("AI", "ai", "required", "technical"),),
            description_hash="p",
        ),
    )
    print("=== Title AI & ML Engineer does not verify AI skill ===")
    match = ai.requirement_matches[0]
    print(f"skill_status={match['skill_status']} relationship={match['relationship']}")
    if match["skill_status"] == "verified_match":
        errors.append("AI skill verified from job title")

    multi = score_match(
        _snap(),
        JobSnapshot(
            id="j2",
            title="Role",
            country="FR",
            location_text="Paris",
            work_arrangement="on-site",
            contract_type="cdi",
            seniority="junior",
            salary_min=None,
            salary_max=None,
            salary_currency=None,
            salary_period=None,
            language_requirements=(),
            requirements=(
                RequirementFact(
                    "Working proficiency in SQL and Python",
                    "working proficiency in sql and python",
                    "required",
                    "technical",
                ),
            ),
            description_hash="p",
        ),
    )
    print("=== SQL and Python phrase vs Python skill ===")
    mm = multi.requirement_matches[0]
    print(f"full_skill_match={mm['full_skill_match']} skill_status={mm['skill_status']}")
    if mm["full_skill_match"]:
        errors.append("multi-skill phrase counted as full Python match")

    job = Job(
        title="Staff AI Engineer",
        seniority="staff",
        company_name="Co",
        location_text="Nantes, France",
        country="FR",
    )
    rec = adjust_recommendation(
        "consider",
        job,
        {"experience_levels": ["Junior"], "prioritize_junior": True},
        overall_score=87.5,
        compatibility_status="scored",
        seniority_score=20.0,
        missing_required_skills=[],
        technical_score=85.0,
    )
    print("=== Junior search + senior listing recommendation ===")
    print(f"recommendation={rec}")
    if rec != "low_priority":
        errors.append("senior listing not downgraded on junior search")

    elig = classify_remote_eligibility("Remote", None, "remote", target_country="FR")
    print("=== Bare remote eligibility for France ===")
    print(f"eligibility={elig}")
    if elig != "unspecified_remote":
        errors.append("bare remote not classified as unspecified")

    refined = refine_job_requirements(
        JobExtractionResult(
            requirements=[
                ExtractedRequirement(
                    name="Internship allowance and MacBook",
                    normalized_name="internship allowance and macbook",
                    requirement_type="required",
                    category="experience",
                    evidence_text="Internship allowance and MacBook",
                )
            ]
        )
    )
    print("=== Benefits sentence refinement ===")
    print(f"category={refined.requirements[0].category}")
    if refined.requirements[0].category == "experience":
        errors.append("benefits still classified as experience")

    if errors:
        print("\nFAILED:", "; ".join(errors))
        return 1
    print("\nAll phase 3 proof checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())