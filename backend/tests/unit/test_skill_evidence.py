from app.modules.matching.engine import (
    CandidateSkillFact,
    CandidateSnapshot,
    JobSnapshot,
    PreferenceFact,
    RequirementFact,
    score_match,
)


def _candidate(**overrides) -> CandidateSnapshot:
    payload = dict(
        id="cand-1",
        location="Montpellier, France",
        skills=(CandidateSkillFact("skill-python", "Python", "python", None),),
        experience=(),
        education=(),
        projects=(),
        evidence=(),
        preferences=PreferenceFact(target_countries=("FR",), languages=("French",)),
    )
    payload.update(overrides)
    return CandidateSnapshot(**payload)


def _job(*requirements: RequirementFact, **overrides) -> JobSnapshot:
    payload = dict(
        id="job-1",
        title="Stage Data IA",
        country="FR",
        location_text="Montpellier, France",
        work_arrangement=None,
        contract_type="internship",
        seniority="intern",
        salary_min=None,
        salary_max=None,
        salary_currency=None,
        salary_period=None,
        language_requirements=(),
        requirements=requirements,
        description_hash="evidence",
    )
    payload.update(overrides)
    return JobSnapshot(**payload)


def _status(result, name: str) -> str:
    match = next(item for item in result.requirement_matches if item["original_wording"] == name)
    return match["skill_status"]


def test_four_skill_evidence_states_are_distinct() -> None:
    verified = score_match(
        _candidate(),
        _job(RequirementFact("Python", "python", "required", "technical")),
    )
    assert _status(verified, "Python") == "verified_match"
    assert verified.score_breakdown["technical_skills"] == 100.0
    assert verified.compatibility_status == "scored"

    unverified = score_match(
        _candidate(),
        _job(
            RequirementFact("Python", "python", "required", "technical"),
            RequirementFact(
                "Appétence pour la data",
                "appétence pour la data",
                "required",
                "technical",
            ),
        ),
    )
    assert _status(unverified, "Python") == "verified_match"
    assert _status(unverified, "Appétence pour la data") == "unverified_potential_match"
    appetence = next(
        item
        for item in unverified.requirement_matches
        if item["original_wording"] == "Appétence pour la data"
    )
    assert appetence["verification_status"] == "unverified_potential_match"
    assert "Appétence pour la data" not in unverified.missing_required_skills
    assert unverified.score_breakdown["technical_skills"] == 100.0
    assert unverified.skill_evidence_coverage == 50.0
    assert unverified.confidence == 50.0
    assert unverified.coverage < verified.coverage

    missing = score_match(
        _candidate(),
        _job(
            RequirementFact("Python", "python", "required", "technical"),
            RequirementFact("Kubernetes", "kubernetes", "required", "technical"),
        ),
    )
    assert _status(missing, "Kubernetes") == "confirmed_missing"
    kubernetes = next(
        item for item in missing.requirement_matches if item["original_wording"] == "Kubernetes"
    )
    assert kubernetes["relationship"] == "unrelated"
    assert kubernetes["verification_status"] == "confirmed_missing"
    assert kubernetes["skill_status"] == kubernetes["verification_status"]
    assert "Kubernetes" in missing.missing_required_skills
    assert missing.score_breakdown["technical_skills"] == 50.0
    assert any("confirmed missing" in item for item in missing.gaps)
    assert not any("not a confirmed" in item for item in missing.unknowns)

    unknown = score_match(
        _candidate(skills=(), projects=(), experience=(), evidence=()),
        _job(RequirementFact("Kubernetes", "kubernetes", "required", "technical")),
    )
    assert unknown.score_breakdown["technical_skills"] is None
    assert "Kubernetes" not in unknown.missing_required_skills
    assert unknown.compatibility_status == "insufficient_evidence"
    assert unknown.overall_score is None


def test_unverified_requirement_does_not_score_as_a_missing_skill() -> None:
    verified_only = score_match(
        _candidate(),
        _job(RequirementFact("Python", "python", "required", "technical")),
    )
    with_unverified = score_match(
        _candidate(),
        _job(
            RequirementFact("Python", "python", "required", "technical"),
            RequirementFact(
                "Appétence pour la data",
                "appétence pour la data",
                "required",
                "technical",
            ),
        ),
    )
    with_missing = score_match(
        _candidate(),
        _job(
            RequirementFact("Python", "python", "required", "technical"),
            RequirementFact("Kubernetes", "kubernetes", "required", "technical"),
        ),
    )
    assert with_unverified.score_breakdown["technical_skills"] == (
        verified_only.score_breakdown["technical_skills"]
    )
    assert with_missing.score_breakdown["technical_skills"] < (
        with_unverified.score_breakdown["technical_skills"]
    )
    assert with_unverified.confidence < verified_only.confidence


def test_related_skill_stays_partial_and_is_not_a_full_match() -> None:
    result = score_match(
        _candidate(skills=(CandidateSkillFact("skill-sql", "SQL", "sql", None),)),
        _job(RequirementFact("PostgreSQL", "postgresql", "required", "technical")),
    )
    match = result.requirement_matches[0]
    assert match["relationship"] == "strongly_related"
    assert match["full_skill_match"] is False
    assert match["skill_status"] == "related_partial"
    assert result.score_breakdown["technical_skills"] == 60.0
    assert "PostgreSQL" not in result.missing_required_skills


def test_location_only_match_has_no_overall_compatibility_score() -> None:
    result = score_match(
        _candidate(),
        _job(
            RequirementFact(
                "Build internal products",
                "build internal products",
                "required",
                "experience",
            )
        ),
    )
    assert result.score_breakdown["technical_skills"] is None
    assert result.score_breakdown["location_contract"] == 100.0
    assert result.overall_score is None
    assert result.compatibility_status == "insufficient_evidence"
    assert result.recommendation == "insufficient_evidence"
    assert result.recommendation not in {"prioritize", "consider", "low_priority"}
    assert any("insufficient evidence" in item for item in result.unknowns)
