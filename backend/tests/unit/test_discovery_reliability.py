"""Regressions for discovery attrition, semantics, education, dedup, and source reporting."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.ai.extraction.refine import refine_job_requirements
from app.ai.extraction.schema import ExtractedRequirement, JobExtractionResult
from app.modules.matching.engine import (
    CandidateSkillFact,
    CandidateSnapshot,
    EducationFact,
    ExperienceFact,
    JobSnapshot,
    PreferenceFact,
    RequirementFact,
    score_experience,
    score_match,
)
from app.modules.matching.relations import classify_pair
from app.modules.search.dedup import same_vacancy_records
from app.modules.search.filters import job_matches_query, query_exclusion_reason, role_matches_text
from app.modules.search.locations import location_matches
from app.modules.search.market import build_market_report
from app.modules.search.ranking import adjust_recommendation


def _job(**overrides):
    values = {
        "id": uuid4(),
        "title": "Junior Data Engineer",
        "company_name": "Example",
        "location_text": "Montpellier, France",
        "country": "FR",
        "work_arrangement": "hybrid",
        "contract_type": "cdi",
        "seniority": "junior",
        "salary_max": 45000,
        "published_at": datetime.now(UTC),
        "original_description": "Python and Spark required.",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_junior_role_token_is_not_required_in_title() -> None:
    assert role_matches_text("Data Engineer Internship", "Junior Data Engineer")
    assert role_matches_text("Junior Data Engineer Montpellier", "Junior Data Engineer")
    assert not role_matches_text("Machine Learning Engineer", "Junior Data Engineer")
    assert not role_matches_text("Engineering Manager", "Junior Data Engineer")
    assert query_exclusion_reason(
        _job(title="Junior Machine Learning Engineer", location_text="Remote", country=None),
        {
            "role": "Junior Data Engineer",
            "locations": ["Montpellier"],
            "radius_km": 50,
            "keywords": [],
            "exclusions": [],
            "work_arrangements": ["hybrid", "on-site"],
            "contract_types": ["cdi", "alternance", "internship", "cdd"],
        },
    ) == "role_title_mismatch"


def test_radius_expands_montpellier_area() -> None:
    assert location_matches(
        requested=["Montpellier"],
        location_text="Lattes, France",
        country="FR",
        radius_km=50,
    )


def test_missing_contract_does_not_exclude_when_not_filtered() -> None:
    query = {"role": "Data Scientist", "locations": ["France"]}
    assert job_matches_query(_job(title="Data Scientist", contract_type=None), query)


def test_pytorch_is_not_strongly_related_to_pyspark() -> None:
    relationship, method, _confidence, _similarity = classify_pair("PyTorch", "PySpark")
    assert relationship in {"unrelated", "uncertain"}
    assert method in {"unrelated_table", "semantic", "none", "ambiguous"}


def test_aws_is_not_related_to_java() -> None:
    relationship, _method, _confidence, _similarity = classify_pair("AWS", "Java")
    assert relationship == "unrelated"


def test_languages_heading_stays_uncertain() -> None:
    relationship, _method, _confidence, _similarity = classify_pair("Languages", "Java")
    assert relationship == "uncertain"


def test_sql_and_python_matches_python_skill_not_fastapi() -> None:
    candidate = CandidateSnapshot(
        id="c1",
        location="France",
        skills=(
            CandidateSkillFact("s1", "Python", "python", None),
            CandidateSkillFact("s2", "FastAPI", "fastapi", None),
        ),
        experience=(),
        education=(),
        projects=(),
        evidence=(),
        preferences=PreferenceFact(),
    )
    result = score_match(
        candidate,
        JobSnapshot(
            id="j1",
            title="Data Scientist",
            country="FR",
            location_text="France",
            work_arrangement=None,
            contract_type=None,
            seniority=None,
            salary_min=None,
            salary_max=None,
            salary_currency=None,
            salary_period=None,
            language_requirements=(),
            requirements=(
                RequirementFact("SQL and Python", "sql and python", "required", "technical"),
            ),
            description_hash="x",
        ),
    )
    match = result.requirement_matches[0]
    assert match["relationship"] == "equivalent"
    assert match["candidate_skill"] == "Python"


def test_degree_requirement_not_verified_from_empty_education() -> None:
    candidate = CandidateSnapshot(
        id="c1",
        location="Montpellier",
        skills=(),
        experience=(
            ExperienceFact("e1", "KREATEK", "AI & ML Engineer", None),
        ),
        education=(EducationFact("ed1", None, None, None, None),),
        projects=(),
        evidence=(),
        preferences=PreferenceFact(),
    )
    job = JobSnapshot(
        id="j1",
        title="ML Engineer",
        country="FR",
        location_text="Remote",
        work_arrangement="remote",
        contract_type="contractor",
        seniority="junior",
        salary_min=None,
        salary_max=None,
        salary_currency=None,
        salary_period=None,
        language_requirements=(),
        requirements=(
            RequirementFact(
                "BS in Computer Science",
                "bs in computer science",
                "required",
                "education",
            ),
        ),
        description_hash="deg",
    )
    dim = score_experience(candidate, job)
    assert dim.score is None
    assert not any("supported by candidate" in item for item in dim.strengths)


def test_decathlon_duplicate_listings_merge() -> None:
    description = (
        "Data science internship in forecasting. Python, PySpark, and SQL required. "
        "Professional English required."
    )
    assert same_vacancy_records(
        company_a="Decathlontechnology",
        title_a="Data Scientist - Internship - Downstream Forecast",
        location_a="Lille; Paris",
        description_a=description,
        company_b="junior-data-scientist-downstream-demand-forecast-value-chain",
        title_b="Data Scientist - Internship - Downstream Forecast",
        location_b="Lille; Paris",
        description_b=description,
    )


def test_refine_moves_macbook_and_english_out_of_technical() -> None:
    result = refine_job_requirements(
        JobExtractionResult(
            requirements=[
                ExtractedRequirement(
                    name="MacBook provided",
                    normalized_name="macbook provided",
                    requirement_type="required",
                    category="experience",
                    evidence_text="MacBook provided",
                ),
                ExtractedRequirement(
                    name="English",
                    normalized_name="english",
                    requirement_type="required",
                    category="technical",
                    evidence_text="Professional English required",
                ),
            ]
        )
    )
    categories = {item.name: item.category for item in result.requirements}
    assert categories["MacBook provided"] == "other"
    assert categories["English"] == "language"


@patch("app.modules.search.market.get_or_create_profile")
def test_market_report_counts_reused_sources_separately(mock_profile) -> None:
    mock_profile.return_value = MagicMock(skills=[])
    payload = build_market_report(
        MagicMock(),
        query={"role": "Data Scientist"},
        jobs=[],
        source_rows=[
            {"status": "succeeded", "error_code": None, "name": "Jobicy"},
            {"status": "reused", "error_code": "RATE_LIMITED", "name": "Remotive"},
        ],
        discovered_count=0,
        duplicate_count=0,
    )
    assert payload["coverage"]["sources_fresh"] == 1
    assert payload["coverage"]["sources_reused"] == 1


def test_scientist_plural_matches_data_scientist_role() -> None:
    assert role_matches_text("Data Scientists — Machine Learning", "Data Scientist")


def test_senior_listing_recommendation_softened_on_junior_search() -> None:
    senior = _job(title="Senior Data Scientist", seniority="senior")
    adjusted = adjust_recommendation(
        "prioritize",
        senior,
        {"experience_levels": ["Junior", "Graduate"], "prioritize_junior": True},
        overall_score=64.0,
        compatibility_status="scored",
        seniority_score=None,
    )
    assert adjusted == "consider"