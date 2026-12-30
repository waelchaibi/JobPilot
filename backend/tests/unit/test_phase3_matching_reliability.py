"""Phase 3 regressions: skill evidence, multi-skill phrases, seniority, geography, extraction."""

from __future__ import annotations

from app.ai.extraction.refine import refine_job_requirements
from app.ai.extraction.schema import ExtractedRequirement, JobExtractionResult
from app.modules.jobs.models import Job
from app.modules.matching.engine import (
    CandidateSkillFact,
    CandidateSnapshot,
    ExperienceFact,
    JobSnapshot,
    PreferenceFact,
    ProjectFact,
    RequirementFact,
    score_match,
)
from app.modules.matching.relations import EvidenceCandidate, classify_pair, match_requirement
from app.modules.search.locations import classify_remote_eligibility, location_matches
from app.modules.search.ranking import adjust_recommendation


def _candidate(**kwargs) -> CandidateSnapshot:
    base = dict(
        id="c1",
        location="Montpellier, France",
        skills=(CandidateSkillFact("s1", "Python", "python", None),),
        experience=(),
        education=(),
        projects=(),
        evidence=(),
        preferences=PreferenceFact(target_countries=("FR",), languages=("French",)),
    )
    base.update(kwargs)
    return CandidateSnapshot(**base)


def _job(*requirements: RequirementFact, **kwargs) -> JobSnapshot:
    base = dict(
        id="j1",
        title="Role",
        country="FR",
        location_text="Paris, France",
        work_arrangement="on-site",
        contract_type="cdi",
        seniority="junior",
        salary_min=None,
        salary_max=None,
        salary_currency=None,
        salary_period=None,
        language_requirements=(),
        requirements=requirements or kwargs.pop("requirements", ()),
        description_hash="h",
    )
    base.update(kwargs)
    return JobSnapshot(**base)


def test_job_title_does_not_verify_ai_skill() -> None:
    candidate = _candidate(
        skills=(),
        experience=(
            ExperienceFact(
                "e1",
                "KREATEK",
                "AI & ML Engineer",
                "Built dashboards and reported metrics weekly.",
            ),
        ),
    )
    result = score_match(candidate, _job(RequirementFact("AI", "ai", "required", "technical")))
    match = result.requirement_matches[0]
    assert match["skill_status"] != "verified_match"
    assert match["skill_status"] in {
        "unverified_potential_match",
        "related_partial",
        "confirmed_missing",
        "insufficient_evidence",
    }


def test_multi_skill_python_phrase_is_partial_not_full_python() -> None:
    for phrase in (
        "Python and coding agents",
        "Python, SQL and data pipelines",
        "Python and cloud infrastructure",
        "Working proficiency in SQL and Python",
        "Maîtrise de Python et SQL pour les pipelines",
    ):
        req = RequirementFact(phrase, phrase.lower(), "required", "technical")
        result = score_match(_candidate(), _job(req))
        match = result.requirement_matches[0]
        assert match["full_skill_match"] is False
        assert match["skill_status"] in {"related_partial", "unverified_potential_match"}


def test_years_phrase_with_python_is_not_full_equivalence() -> None:
    phrase = (
        "6+ years of experience as a software engineer, with significant Python experience"
    )
    rel, _m, _c, _s = classify_pair(phrase, "Python")
    assert rel != "equivalent"
    req = RequirementFact(phrase, phrase.lower(), "required", "technical")
    result = score_match(_candidate(), _job(req))
    assert result.requirement_matches[0]["full_skill_match"] is False


def test_junior_search_downgrades_senior_recommendation_not_score() -> None:
    job = Job(
        title="Staff AI Engineer",
        seniority="staff",
        company_name="Co",
        location_text="Nantes, France",
        country="FR",
    )
    raw_score = 87.5
    adjusted = adjust_recommendation(
        "consider",
        job,
        {"experience_levels": ["Junior", "Graduate"], "prioritize_junior": True},
        overall_score=raw_score,
        compatibility_status="scored",
        seniority_score=20.0,
        missing_required_skills=[],
        technical_score=85.0,
    )
    assert adjusted == "low_priority"
    assert raw_score == 87.5


def test_seniority_alignment_uses_search_levels_when_preferences_empty() -> None:
    result = score_match(
        _candidate(preferences=PreferenceFact()),
        _job(RequirementFact("Python", "python", "required", "technical"), seniority="staff"),
        search_context={"experience_levels": ["Junior"], "locations": ["France"]},
    )
    assert result.score_breakdown["seniority_alignment"] == 20.0


def test_bare_remote_not_france_eligible() -> None:
    assert classify_remote_eligibility(
        "Remote", None, "remote", target_country="FR"
    ) == "unspecified_remote"
    assert not location_matches(
        requested=["France"],
        location_text="Remote",
        country=None,
        work_arrangement="remote",
    )


def test_worldwide_remote_still_matches_france_search() -> None:
    assert location_matches(
        requested=["France"],
        location_text="Worldwide",
        country=None,
        work_arrangement="remote",
    )


def test_emea_list_without_france_is_unavailable() -> None:
    assert not location_matches(
        requested=["France"],
        location_text="EMEA, LATAM, Canada, USA",
        country=None,
        work_arrangement="remote",
    )


def test_confirmed_missing_lowers_recommendation() -> None:
    result = score_match(
        _candidate(),
        _job(
            RequirementFact("Python", "python", "required", "technical"),
            RequirementFact("Kubernetes", "kubernetes", "required", "technical"),
        ),
    )
    assert "Kubernetes" in result.missing_required_skills
    assert result.recommendation in {"low_priority", "consider"}
    assert result.score_breakdown["technical_skills"] == 50.0


def test_single_missing_preferred_still_allows_consider() -> None:
    result = score_match(
        _candidate(),
        _job(
            RequirementFact("Python", "python", "required", "technical"),
            RequirementFact("Rust", "rust", "preferred", "technical"),
        ),
    )
    assert "Rust" in result.missing_preferred_skills
    assert result.recommendation in {"prioritize", "consider"}


def test_benefits_not_kept_as_experience_requirement() -> None:
    raw = JobExtractionResult(
        requirements=[
            ExtractedRequirement(
                name="Internship allowance and MacBook provided",
                normalized_name="internship allowance and macbook provided",
                requirement_type="required",
                category="experience",
                evidence_text="Internship allowance and MacBook provided",
            )
        ]
    )
    refined = refine_job_requirements(raw)
    assert refined.requirements[0].category == "other"
    assert refined.requirements[0].requirement_type == "preferred"


def test_internship_package_hardware_not_experience_or_technical() -> None:
    sentence = "Competitive internship package with hardware"
    raw = JobExtractionResult(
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
    refined = refine_job_requirements(raw)
    assert refined.requirements[0].category == "other"
    assert refined.requirements[0].requirement_type == "preferred"


def test_invalid_education_label_not() -> None:
    raw = JobExtractionResult(
        education_requirements="Not",
        requirements=[
            ExtractedRequirement(
                name="Not",
                normalized_name="not",
                requirement_type="required",
                category="education",
            )
        ],
    )
    refined = refine_job_requirements(raw)
    assert refined.education_requirements is None
    assert not any(item.category == "education" for item in refined.requirements)


def test_title_evidence_blocked_for_listed_skill_requirement() -> None:
    evidence = [
        EvidenceCandidate(
            original="AI & ML Engineer",
            entity_type="experience",
            entity_id="e1",
            label="AI & ML Engineer",
            detail="Short summary without stack detail.",
            evidence_strength="experience_description",
            verification_status="supported_by_record",
            source_section="experience",
            context_text="AI & ML Engineer Short summary without stack detail.",
        )
    ]
    classified = match_requirement(
        original_wording="Machine Learning",
        normalized_name="machine learning",
        requirement_type="required",
        source_section="technical",
        context=None,
        extraction_confidence=0.9,
        evidence=evidence,
    )
    assert classified.relationship != "equivalent"
    assert classified.full_skill_match is False


def test_project_description_still_verifies_python() -> None:
    candidate = _candidate(
        skills=(),
        projects=(
            ProjectFact(
                "p1",
                "ETL",
                "Built production Python pipelines for scoring models.",
                ("Python",),
                None,
            ),
        ),
    )
    result = score_match(
        candidate,
        _job(RequirementFact("Python", "python", "required", "technical")),
    )
    assert result.requirement_matches[0]["skill_status"] == "verified_match"