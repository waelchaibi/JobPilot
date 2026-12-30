#!/usr/bin/env python3
"""Phase 3 proof capture: identical inputs; run from each checkout (e.g. 73d0817 vs 10849d0)."""

from __future__ import annotations

import inspect
import sys

# Shared proof inputs (same on before and after commits).
REQ_AI_NAME = "AI"
REQ_AI_NORM = "ai"
REQ_MULTI_NAME = "Working proficiency in SQL and Python"
REQ_MULTI_NORM = "working proficiency in sql and python"
BENEFIT_DECATHLON = "Internship allowance and MacBook provided for the internship"
BENEFIT_PACKAGE = "Competitive internship package with hardware"

SEARCH_CTX = {
    "locations": ["France"],
    "experience_levels": ["Junior"],
    "prioritize_junior": True,
}


def _score_match(score_match, candidate, job, search_context):
    params = inspect.signature(score_match).parameters
    if "search_context" in params:
        return score_match(candidate, job, search_context=search_context)
    return score_match(candidate, job)


def _adjust(adjust_recommendation, **kwargs):
    params = inspect.signature(adjust_recommendation).parameters
    filtered = {k: v for k, v in kwargs.items() if k in params}
    return adjust_recommendation(**filtered)


def run_capture() -> int:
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
    from app.modules.search.locations import location_matches
    from app.modules.search.ranking import adjust_recommendation

    snap = CandidateSnapshot(
        id="proof",
        location="Montpellier, France",
        skills=(CandidateSkillFact("s1", "Python", "python", None),),
        experience=(
            ExperienceFact("e1", "Co", "AI & ML Engineer", "Weekly reporting only."),
        ),
        education=(),
        projects=(),
        evidence=(),
        preferences=PreferenceFact(target_countries=("FR",)),
    )

    print("=== AI title does not verify AI skill ===")
    r = _score_match(
        score_match,
        snap,
        JobSnapshot(
            id="j1",
            title="ML Intern",
            country="FR",
            location_text="Paris",
            work_arrangement="on-site",
            contract_type="internship",
            seniority="junior",
            salary_min=None,
            salary_max=None,
            salary_currency=None,
            salary_period=None,
            language_requirements=(),
            requirements=(
                RequirementFact(REQ_AI_NAME, REQ_AI_NORM, "required", "technical"),
            ),
            description_hash="p",
        ),
        SEARCH_CTX,
    )
    m = r.requirement_matches[0]
    print(f"skill_status={m['skill_status']} relationship={m['relationship']}")

    print("=== Python and SQL partial match ===")
    r2 = _score_match(
        score_match,
        snap,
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
                    REQ_MULTI_NAME,
                    REQ_MULTI_NORM,
                    "required",
                    "technical",
                ),
            ),
            description_hash="p",
        ),
        SEARCH_CTX,
    )
    m2 = r2.requirement_matches[0]
    print(
        f"full_skill_match={m2.get('full_skill_match')} "
        f"skill_status={m2['skill_status']}"
    )

    print("=== Junior search seniority mismatch (product) ===")
    r3 = _score_match(
        score_match,
        snap,
        JobSnapshot(
            id="j3",
            title="Staff AI Engineer",
            country="FR",
            location_text="Nantes, France",
            work_arrangement="hybrid",
            contract_type="cdi",
            seniority="staff",
            salary_min=None,
            salary_max=None,
            salary_currency=None,
            salary_period=None,
            language_requirements=(),
            requirements=(RequirementFact("Python", "python", "required", "technical"),),
            description_hash="p",
        ),
        SEARCH_CTX,
    )
    seniority_concerns = [
        c for c in r3.concerns if "seniority" in c.lower() or "Seniority" in c
    ]
    print(f"seniority_alignment={r3.score_breakdown.get('seniority_alignment')}")
    print(f"seniority_concerns={seniority_concerns}")
    job = Job(
        title="Staff AI Engineer",
        seniority="staff",
        company_name="Co",
        location_text="Nantes, France",
        country="FR",
    )
    rec = _adjust(
        adjust_recommendation,
        recommendation=r3.recommendation,
        job=job,
        query=SEARCH_CTX,
        overall_score=r3.overall_score,
        compatibility_status="scored",
        seniority_score=r3.score_breakdown.get("seniority_alignment"),
        missing_required_skills=list(r3.missing_required_skills or []),
        technical_score=r3.score_breakdown.get("technical_skills"),
    )
    print(f"recommendation={rec}")

    print("=== France search remote uncertainty (product) ===")
    r4 = _score_match(
        score_match,
        snap,
        JobSnapshot(
            id="j4",
            title="ML Engineer",
            country=None,
            location_text="Remote",
            work_arrangement="remote",
            contract_type="cdi",
            seniority="mid",
            salary_min=None,
            salary_max=None,
            salary_currency=None,
            salary_period=None,
            language_requirements=(),
            requirements=(RequirementFact("Python", "python", "required", "technical"),),
            description_hash="p",
        ),
        SEARCH_CTX,
    )
    remote_unknowns = [u for u in r4.unknowns if "Remote work eligibility" in u]
    print(
        "location_filter_match="
        f"{location_matches(requested=['France'], location_text='Remote', country=None, work_arrangement='remote')}"
    )
    print(f"remote_eligibility_unknowns={remote_unknowns}")

    print("=== Benefits extraction refine ===")
    for label, sentence in (
        ("decathlon", BENEFIT_DECATHLON),
        ("package_hardware", BENEFIT_PACKAGE),
    ):
        ref = refine_job_requirements(
            JobExtractionResult(
                requirements=[
                    ExtractedRequirement(
                        name=sentence[:255],
                        normalized_name=sentence.lower()[:255],
                        requirement_type="required",
                        category="experience",
                        evidence_text=sentence,
                    )
                ]
            )
        )
        item = ref.requirements[0]
        print(
            f"{label}: category={item.category} "
            f"requirement_type={item.requirement_type}"
        )

    return 0


if __name__ == "__main__":
    sys.exit(run_capture())