import pytest

from app.modules.matching.engine import (
    SCORE_DISCLAIMER,
    CandidateSkillFact,
    CandidateSnapshot,
    JobSnapshot,
    PreferenceFact,
    RequirementFact,
    score_match,
)
from app.modules.matching.normalize import skills_equivalent, skills_related
from app.modules.matching.weights import DEFAULT_WEIGHTS, WeightValidationError, normalize_weights


def _candidate(**overrides) -> CandidateSnapshot:
    payload = dict(
        id="cand-1",
        location="Lyon, France",
        skills=(
            CandidateSkillFact("skill-python", "Python", "python", "intermediate"),
            CandidateSkillFact("skill-sql", "SQL", "sql", "intermediate"),
        ),
        experience=(),
        education=(),
        projects=(),
        evidence=(),
        preferences=PreferenceFact(
            target_roles=("Data Engineer",),
            target_countries=("FR",),
            contract_types=("CDI",),
            work_arrangements=("hybrid",),
            seniority_levels=("junior",),
            salary_min=35000,
            salary_max=45000,
            salary_currency="EUR",
            languages=("French", "English"),
        ),
    )
    payload.update(overrides)
    return CandidateSnapshot(**payload)


def _job(**overrides) -> JobSnapshot:
    payload = dict(
        id="job-1",
        title="Junior Data Engineer",
        country="FR",
        location_text="Lyon, France",
        work_arrangement="hybrid",
        contract_type="CDI",
        seniority="junior",
        salary_min=None,
        salary_max=None,
        salary_currency=None,
        salary_period=None,
        language_requirements=(),
        requirements=(
            RequirementFact("Python", "python", "required", "technical"),
            RequirementFact("SQL", "sql", "required", "technical"),
            RequirementFact("Looker", "looker", "preferred", "technical"),
        ),
        description_hash="abc",
    )
    payload.update(overrides)
    return JobSnapshot(**payload)


def test_default_weights_sum_to_100() -> None:
    assert sum(DEFAULT_WEIGHTS.values()) == 100
    assert normalize_weights(None)["technical_skills"] == 35


def test_weights_are_normalized_when_they_do_not_sum_to_100() -> None:
    weights = normalize_weights(
        {
            "technical_skills": 70,
            "experience_alignment": 40,
            "seniority_alignment": 30,
            "location_contract": 30,
            "languages": 20,
            "salary": 10,
        }
    )
    assert abs(sum(weights.values()) - 100) < 0.01
    assert weights["technical_skills"] == 35


def test_invalid_weights_are_rejected() -> None:
    with pytest.raises(WeightValidationError):
        normalize_weights({"technical_skills": -1})
    with pytest.raises(WeightValidationError):
        normalize_weights({"unknown": 10})


def test_synonyms_are_equivalent_and_related_skills_are_not() -> None:
    assert skills_equivalent("Postgres", "PostgreSQL")
    assert skills_related("SQL", "dbt")
    assert not skills_equivalent("SQL", "dbt")


def test_unknown_salary_is_excluded_and_not_scored_as_zero() -> None:
    result = score_match(_candidate(), _job())
    assert result.score_breakdown["salary"] is None
    assert result.score_breakdown["languages"] is None
    assert "Job salary is unknown." in result.unknowns
    assert result.overall_score is not None
    assert result.coverage < 100
    assert result.score_is_hiring_probability is False
    assert "not a probability" in result.score_disclaimer.lower()
    assert result.score_disclaimer == SCORE_DISCLAIMER


def test_confirmed_missing_preferred_skill_lowers_the_average() -> None:
    result = score_match(_candidate(), _job())
    looker = next(
        item for item in result.requirement_matches if item["original_wording"] == "Looker"
    )
    assert looker["relationship"] in {"unrelated", "uncertain"}
    assert looker["full_skill_match"] is False
    assert looker["skill_status"] == "confirmed_missing"
    assert "Looker" in result.missing_preferred_skills
    # Python and SQL match. Preferred Looker is a confirmed gap and lowers the average.
    assert result.score_breakdown["technical_skills"] == 80.0


def test_related_skill_is_explained_and_not_treated_as_equivalent() -> None:
    candidate = _candidate(
        skills=(CandidateSkillFact("skill-sql", "SQL", "sql", None),),
    )
    job = _job(requirements=(RequirementFact("dbt", "dbt", "required", "technical"),))
    result = score_match(candidate, job)
    assert result.score_breakdown["technical_skills"] == 60.0
    assert any(
        "related" in item and "not treated as equivalent" in item for item in result.strengths
    )


def test_same_inputs_reproduce_the_same_score() -> None:
    first = score_match(_candidate(), _job())
    second = score_match(_candidate(), _job())
    assert first.as_output() == second.as_output()


def test_missing_required_and_preferred_skills_are_listed_separately() -> None:
    result = score_match(_candidate(), _job())
    assert "Looker" in result.missing_preferred_skills
    assert result.missing_required_skills == []
    incomplete = score_match(
        _candidate(skills=(CandidateSkillFact("skill-python", "Python", "python", None),)),
        _job(),
    )
    assert "SQL" in incomplete.missing_required_skills
    assert "Looker" in incomplete.missing_preferred_skills
    assert any("SQL" in item and "confirmed missing" in item for item in incomplete.gaps)


def test_empty_profile_does_not_invent_skills() -> None:
    candidate = _candidate(skills=(), projects=(), evidence=())
    result = score_match(candidate, _job())
    assert result.score_breakdown["technical_skills"] is None
    assert any("No candidate skills" in item for item in result.unknowns)
    assert result.evidence_refs == [] or all(
        item["entity_type"] != "skill" for item in result.evidence_refs
    )


def test_salary_below_preference_is_a_concern() -> None:
    result = score_match(
        _candidate(),
        _job(salary_min=25000, salary_max=30000, salary_currency="EUR"),
    )
    assert result.score_breakdown["salary"] == 20.0
    assert any("below" in item for item in result.concerns)


def test_score_uses_configured_weights() -> None:
    equal = {
        "technical_skills": 1,
        "experience_alignment": 0,
        "seniority_alignment": 0,
        "location_contract": 0,
        "languages": 0,
        "salary": 0,
    }
    result = score_match(_candidate(), _job(), equal)
    assert result.overall_score == result.score_breakdown["technical_skills"]
    assert result.weights["technical_skills"] == 100
