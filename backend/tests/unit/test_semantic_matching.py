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
from app.modules.matching.relations import classify_pair


def _candidate(**overrides) -> CandidateSnapshot:
    payload = dict(
        id="cand-1",
        location="Montpellier, France",
        skills=(CandidateSkillFact("skill-python", "Python", "python", "intermediate"),),
        experience=(),
        education=(),
        projects=(),
        evidence=(),
        preferences=PreferenceFact(languages=("French", "English")),
    )
    payload.update(overrides)
    return CandidateSnapshot(**payload)


def _job(*requirements: RequirementFact, **overrides) -> JobSnapshot:
    payload = dict(
        id="job-1",
        title="Stage Data IA",
        country="FR",
        location_text="Paris",
        work_arrangement="on-site",
        contract_type="internship",
        seniority="intern",
        salary_min=None,
        salary_max=None,
        salary_currency=None,
        salary_period=None,
        language_requirements=(),
        requirements=requirements,
        description_hash="fr-en",
    )
    payload.update(overrides)
    return JobSnapshot(**payload)


def _requirement(
    name: str,
    requirement_type: str = "required",
    category: str = "technical",
) -> RequirementFact:
    return RequirementFact(name, name.lower(), requirement_type, category)


def _technical_match(result, wording: str) -> dict:
    return next(item for item in result.requirement_matches if item["original_wording"] == wording)


def test_exact_synonyms_are_equivalent() -> None:
    relationship, method, _confidence, _similarity = classify_pair("Postgres", "PostgreSQL")
    assert relationship == "equivalent"
    assert method in {"exact", "alias"}


def test_french_mastery_phrase_matches_english_python() -> None:
    relationship, _method, _confidence, _similarity = classify_pair("Maîtrise de Python", "Python")
    assert relationship == "equivalent"
    result = score_match(
        _candidate(),
        _job(_requirement("Maîtrise de Python")),
    )
    match = _technical_match(result, "Maîtrise de Python")
    assert match["relationship"] == "equivalent"
    assert match["full_skill_match"] is True
    assert match["canonical_skill"] == "python"
    assert match["candidate_skill"] == "Python"
    assert match["original_wording"] == "Maîtrise de Python"
    assert result.score_breakdown["technical_skills"] == 100.0
    assert "Maîtrise de Python" not in result.missing_required_skills


def test_theodo_maitrises_python_matches_profile_python() -> None:
    result = score_match(_candidate(), _job(_requirement("Maîtrises Python")))
    match = _technical_match(result, "Maîtrises Python")
    assert match["relationship"] == "equivalent"
    assert match["full_skill_match"] is True
    assert result.score_breakdown["technical_skills"] == 100.0


def test_equivalent_different_expressions_french_and_english() -> None:
    pairs = (
        ("REST API development", "Développement d'API REST"),
        ("Building data pipelines", "Conception de pipelines de données"),
        ("Natural Language Processing", "Traitement automatique du langage naturel"),
        (
            "Experience with retrieval-augmented generation",
            "Développement d'applications RAG",
        ),
    )
    for left, right in pairs:
        relationship, method, _confidence, _similarity = classify_pair(left, right)
        assert relationship == "equivalent", (left, right, relationship, method)


def test_semantic_paraphrase_without_alias_can_be_equivalent() -> None:
    relationship, method, _confidence, similarity = classify_pair(
        "building REST services",
        "création de services REST",
    )
    assert relationship == "equivalent"
    assert method == "semantic"
    assert similarity is not None and similarity >= 0.82


def test_fastapi_is_strongly_related_to_python_backend_not_equivalent() -> None:
    relationship, _method, _confidence, _similarity = classify_pair(
        "FastAPI",
        "Python backend development",
    )
    assert relationship == "strongly_related"
    result = score_match(
        _candidate(skills=(CandidateSkillFact("skill-fastapi", "FastAPI", "fastapi", None),)),
        _job(_requirement("Python backend development")),
    )
    match = _technical_match(result, "Python backend development")
    assert match["relationship"] == "strongly_related"
    assert match["full_skill_match"] is False
    assert result.score_breakdown["technical_skills"] == 60.0


def test_python_and_java_are_not_equivalent() -> None:
    relationship, _method, _confidence, _similarity = classify_pair("Python", "Java")
    assert relationship == "unrelated"
    result = score_match(
        _candidate(skills=(CandidateSkillFact("skill-java", "Java", "java", None),)),
        _job(_requirement("Python")),
    )
    match = _technical_match(result, "Python")
    assert match["relationship"] == "unrelated"
    assert match["full_skill_match"] is False
    assert result.score_breakdown["technical_skills"] == 0.0
    assert "Python" in result.missing_required_skills


def test_postgresql_and_sql_are_related_not_full_expertise() -> None:
    relationship, _method, _confidence, _similarity = classify_pair("PostgreSQL", "SQL")
    assert relationship == "strongly_related"
    result = score_match(
        _candidate(skills=(CandidateSkillFact("skill-sql", "SQL", "sql", None),)),
        _job(_requirement("PostgreSQL")),
    )
    match = _technical_match(result, "PostgreSQL")
    assert match["relationship"] == "strongly_related"
    assert match["full_skill_match"] is False
    assert result.score_breakdown["technical_skills"] == 60.0


def test_skill_only_in_project_description_is_contextual_evidence() -> None:
    candidate = _candidate(
        skills=(),
        projects=(
            ProjectFact(
                "proj-1",
                "Invoice assistant",
                "Built a Python pipeline with OCR and an LLM for expense categorisation.",
                (),
                None,
            ),
        ),
    )
    result = score_match(candidate, _job(_requirement("Maîtrise de Python")))
    match = _technical_match(result, "Maîtrise de Python")
    assert match["relationship"] == "equivalent"
    assert match["full_skill_match"] is True
    assert match["evidence_strength"] == "project_description"
    assert match["supporting_evidence"]["entity_type"] == "project"
    assert result.score_breakdown["technical_skills"] == 100.0


def test_ambiguous_description_stays_uncertain() -> None:
    relationship, _method, _confidence, _similarity = classify_pair(
        "Appétence pour la data",
        "Python",
    )
    assert relationship == "uncertain"
    result = score_match(_candidate(), _job(_requirement("Appétence pour la data")))
    match = _technical_match(result, "Appétence pour la data")
    assert match["relationship"] == "uncertain"
    assert match["full_skill_match"] is False
    assert match["skill_status"] == "unverified_potential_match"
    assert "Appétence pour la data" not in result.missing_required_skills
    assert result.score_breakdown["technical_skills"] is None
    assert result.compatibility_status == "insufficient_evidence"
    assert result.overall_score is None


def test_optional_requirement_uses_half_weight_after_classification() -> None:
    result = score_match(
        _candidate(),
        _job(
            _requirement("Maîtrise de Python", "required"),
            _requirement("Java", "preferred"),
        ),
    )
    python_match = _technical_match(result, "Maîtrise de Python")
    java_match = _technical_match(result, "Java")
    assert python_match["relationship"] == "equivalent"
    assert java_match["relationship"] == "unrelated"
    assert java_match["requirement_type"] == "preferred"
    assert "Java" in result.missing_preferred_skills
    assert "Java" not in result.missing_required_skills
    # Required Python matches fully. Preferred Java is a confirmed gap and lowers the score.
    assert result.score_breakdown["technical_skills"] == 66.7


def test_optional_french_synonym_still_matches_and_affects_score() -> None:
    preferred_only = score_match(
        _candidate(),
        _job(_requirement("Maîtrise de Python", "preferred")),
    )
    match = _technical_match(preferred_only, "Maîtrise de Python")
    assert match["relationship"] == "equivalent"
    assert match["requirement_type"] == "preferred"
    assert preferred_only.score_breakdown["technical_skills"] == 100.0

    mixed = score_match(
        _candidate(skills=(CandidateSkillFact("skill-java", "Java", "java", None),)),
        _job(
            _requirement("Java", "required"),
            _requirement("Maîtrise de Python", "preferred"),
        ),
    )
    assert _technical_match(mixed, "Java")["relationship"] == "equivalent"
    assert _technical_match(mixed, "Maîtrise de Python")["relationship"] == "unrelated"
    # Required Java is a full match (weight 1). Optional Python is a confirmed gap and
    # lowers the classified technical average.
    assert mixed.score_breakdown["technical_skills"] == 66.7
    assert "Maîtrise de Python" in mixed.missing_preferred_skills


def test_requirement_match_preserves_structured_fields() -> None:
    result = score_match(
        _candidate(
            experience=(
                ExperienceFact(
                    "exp-1",
                    "KREATEK",
                    "AI Engineer",
                    "Python backend for RAG ingestion and chunking.",
                ),
            )
        ),
        _job(_requirement("Maîtrise de Python")),
    )
    match = _technical_match(result, "Maîtrise de Python")
    for key in (
        "original_wording",
        "canonical_skill",
        "context",
        "supporting_evidence",
        "relationship",
        "confidence",
        "source_section",
        "evidence_strength",
        "verification_status",
        "candidate_skill",
    ):
        assert key in match
    assert match["source_section"] == "technical"
    assert isinstance(result.requirement_matches, list)
    assert not isinstance(result.requirement_matches[0], str)
