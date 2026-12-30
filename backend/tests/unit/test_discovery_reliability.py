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
from app.modules.search.ranking import adjust_recommendation, sort_key
from app.workers.tasks import (
    SEARCH_TASK_SOFT_TIME_LIMIT,
    SEARCH_TASK_TIME_LIMIT,
    execute_search,
)
from tests.fixtures.decathlon_internship_descriptions import (
    DECATHLON_DESCRIPTION_A,
    DECATHLON_DESCRIPTION_B,
    DECATHLON_LOCATION,
    DECATHLON_TITLE,
)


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
    assert not location_matches(
        requested=["Montpellier"],
        location_text="Lattes, France",
        country="FR",
        radius_km=None,
    )
    assert not location_matches(
        requested=["Montpellier"],
        location_text="Béziers, France",
        country="FR",
        work_arrangement="on-site",
        radius_km=50,
    )
    assert not location_matches(
        requested=["Montpellier"],
        location_text="Paris, France",
        country="FR",
        work_arrangement="on-site",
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
    assert match["relationship"] in {"partially_related", "strongly_related"}
    assert match["full_skill_match"] is False
    assert match["skill_status"] == "related_partial"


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


def test_decathlon_duplicate_listings_merge_with_real_descriptions() -> None:
    assert same_vacancy_records(
        company_a="Decathlontechnology",
        title_a=DECATHLON_TITLE,
        location_a=DECATHLON_LOCATION,
        description_a=DECATHLON_DESCRIPTION_A,
        company_b="junior-data-scientist-downstream-demand-forecast-value-chain",
        title_b=DECATHLON_TITLE,
        location_b=DECATHLON_LOCATION,
        description_b=DECATHLON_DESCRIPTION_B,
    )


def test_similar_title_alone_does_not_merge_vacancies() -> None:
    assert not same_vacancy_records(
        company_a="Acme",
        title_a="Data Scientist",
        location_a="Paris",
        description_a="Unique role A: pandas pipelines for retail analytics only.",
        company_b="Beta",
        title_b="Data Scientist II",
        location_b="Paris",
        description_b="Unique role B: fraud models for payments risk only.",
    )


def test_programming_heading_not_related_to_java() -> None:
    relationship, _method, _confidence, _similarity = classify_pair("Programming", "Java")
    assert relationship == "uncertain"


def test_forecasting_sentence_not_equivalent_to_job_title() -> None:
    sentence = (
        "Develop and implement advanced statistical models and machine learning algorithms "
        "for demand forecasting applied for product purchase and replenishment."
    )
    relationship, _method, _confidence, _similarity = classify_pair(sentence, "AI & ML Engineer")
    assert relationship != "equivalent"


def test_job_title_is_not_technical_skill_evidence() -> None:
    candidate = CandidateSnapshot(
        id="c1",
        location="France",
        skills=(),
        experience=(ExperienceFact("e1", "Co", "AI & ML Engineer", None),),
        education=(),
        projects=(),
        evidence=(),
        preferences=PreferenceFact(),
    )
    result = score_match(
        candidate,
        JobSnapshot(
            id="j1",
            title="ML Engineer",
            country="FR",
            location_text="Remote",
            work_arrangement="remote",
            contract_type=None,
            seniority="junior",
            salary_min=None,
            salary_max=None,
            salary_currency=None,
            salary_period=None,
            language_requirements=(),
            requirements=(RequirementFact("Python", "python", "required", "technical"),),
            description_hash="py",
        ),
    )
    assert result.score_breakdown["technical_skills"] is None


def test_python_matches_python_programming_french_and_english() -> None:
    for label in ("Python programming", "Programmation Python", "Maîtrise de Python"):
        relationship, _method, _confidence, _similarity = classify_pair(label, "Python")
        assert relationship == "equivalent", label


def test_pytorch_related_to_machine_learning_not_equivalent() -> None:
    relationship, _method, _confidence, _similarity = classify_pair("PyTorch", "machine learning")
    assert relationship == "strongly_related"
    assert relationship != "equivalent"


def test_junior_priority_reorders_without_changing_compatibility_scores() -> None:
    junior = _job(title="Junior Data Scientist", seniority="junior")
    senior = _job(title="Senior Data Scientist", seniority="senior")
    query = {"experience_levels": ["Junior"], "prioritize_junior": True}
    junior_score = 69.3
    senior_score = 64.0
    ranked = sorted(
        [(junior, junior_score), (senior, senior_score)],
        key=lambda item: sort_key(item[0], item[1], query),
    )
    assert ranked[0][0].title.startswith("Junior")
    assert ranked[0][1] == junior_score
    assert ranked[1][1] == senior_score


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


def test_search_worker_limit_covers_full_analysis_batch() -> None:
    assert SEARCH_TASK_TIME_LIMIT >= 3600
    assert SEARCH_TASK_SOFT_TIME_LIMIT < SEARCH_TASK_TIME_LIMIT
    assert execute_search.time_limit == SEARCH_TASK_TIME_LIMIT
    assert execute_search.soft_time_limit == SEARCH_TASK_SOFT_TIME_LIMIT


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
    assert adjusted == "low_priority"