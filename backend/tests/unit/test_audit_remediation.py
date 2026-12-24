from pathlib import Path

from app.ai.cv_extraction.complete import complete_cv_extraction, normalize_languages
from app.ai.cv_extraction.schema import CvExtractionResult, classify_cv_extraction
from app.ai.extraction.refine import refine_job_requirements
from app.ai.extraction.schema import JobExtractionResult
from app.modules.matching.engine import (
    CandidateSkillFact,
    CandidateSnapshot,
    JobSnapshot,
    PreferenceFact,
    RequirementFact,
    score_match,
)

OWNER_CV = Path(__file__).resolve().parents[1] / "fixtures" / "owner_cv_structure.txt"


def _owner_text() -> str:
    return OWNER_CV.read_text(encoding="utf-8")


def test_incomplete_llama_style_extraction_is_not_succeeded() -> None:
    thin = CvExtractionResult.model_validate(
        {
            "full_name": "Wael CHAIBI",
            "skills": ["Python", "Docker", "Git"],
            "experience": [{"title": "AI & ML Engineer", "company": "KREATEK.TN"}],
            "education": [
                {"title": "Mastère dev, IA et datas", "school": "Ecole Ipssi Montpellier"}
            ],
            "projects": [],
            "languages": ["Français", "Niveau C2", "Anglais", "Niveau C1"],
        }
    )
    assert classify_cv_extraction(thin, _owner_text()) == "partial"


def test_owner_cv_completion_keeps_stated_skills_projects_and_schools() -> None:
    thin = CvExtractionResult.model_validate(
        {
            "full_name": "Wael CHAIBI",
            "skills": [
                "Python",
                "LangChain",
                "ChromaDB",
                "FastAPI",
                "Docker",
                "Git",
                "JavaScript",
                "Java",
                "UiPath",
                "Tesseract",
                "PySpark",
                "Hadoop",
            ],
            "experience": [
                {
                    "title": "AI & ML Engineer",
                    "company": "KREATEK.TN",
                    "duration": "Janvier 2025 à octobre 2025",
                }
            ],
            "education": [
                {
                    "title": "Mastère dev, IA et datas",
                    "school": "Ecole Ipssi Montpellier",
                    "duration": "Depuis novembre 2025",
                },
                {
                    "title": "Diplôme d'ingénieur en génie informatique spécialité Data Science",
                    "school": "ESPRIT",
                    "duration": "Septembre 2021 à décembre 2024",
                },
                {
                    "title": "Classe préparatoire mathématiques-physiques",
                    "school": "IPEIEM El Manar",
                    "duration": "Septembre 2019 à juillet 2021",
                },
            ],
            "projects": [],
            "languages": ["Français", "Niveau C2", "Anglais", "Niveau C1"],
        }
    )
    completed = complete_cv_extraction(thin, _owner_text())
    skills = {item.lower() for item in completed.combined_skills()}
    for skill in ("react", "nodejs", "postgresql", "mongodb", "mysql", "mlflow", "nlp"):
        assert any(skill in item for item in skills)
    assert len(completed.education) == 3
    schools = " ".join(item["institution"] or "" for item in completed.education)
    assert "Ipssi" in schools
    assert "ESPRIT" in schools
    assert "IPEIEM" in schools
    assert all(item.get("degree") and item.get("institution") for item in completed.education)
    assert len(completed.projects) == 2
    assert completed.languages == ["Français (Niveau C2)", "Anglais (Niveau C1)"]
    assert completed.experience[0]["duration"] == "Janvier 2025 à octobre 2025"
    assert classify_cv_extraction(completed, _owner_text()) == "succeeded"
    assert "Kubernetes" not in completed.combined_skills()
    assert completed.location == "34070 Montpellier France"
    assert completed.email is None or "@" in completed.email


def test_location_line_drops_email_and_phone() -> None:
    text = (
        "Alex Martin\n"
        "alex.martin@example.com +33 600000000 34070 Montpellier France\n"
        "Compétences\nPython\n"
    )
    completed = complete_cv_extraction(CvExtractionResult(), text)
    assert completed.location == "34070 Montpellier France"
    assert completed.email == "alex.martin@example.com"


def test_language_levels_are_not_stored_as_separate_languages() -> None:
    assert normalize_languages(["Français", "Niveau C2", "Anglais", "Niveau C1"]) == [
        "Français (Niveau C2)",
        "Anglais (Niveau C1)",
    ]


def test_meal_tickets_are_not_required_technical_skills() -> None:
    result = JobExtractionResult.model_validate(
        {
            "requirements": [
                {
                    "name": "Tickets restaurant",
                    "normalized_name": "tickets restaurant",
                    "requirement_type": "required",
                    "category": "technical",
                    "evidence_text": "Tickets restaurant et remboursement transport",
                },
                {
                    "name": "Maîtrises Python",
                    "normalized_name": "maîtrises python",
                    "requirement_type": "required",
                    "category": "experience",
                    "evidence_text": "Maîtrises Python",
                },
                {
                    "name": "RAG",
                    "normalized_name": "rag",
                    "requirement_type": "required",
                    "category": "experience",
                    "evidence_text": "Experience with RAG and LLM",
                },
            ]
        }
    )
    refined = refine_job_requirements(
        result,
        "Stage Data. Maîtrises Python. Experience with RAG and LLM. Tickets restaurant.",
    )
    by_name = {item.name: item for item in refined.requirements}
    assert by_name["Tickets restaurant"].category == "other"
    assert by_name["Tickets restaurant"].requirement_type != "required"
    assert by_name["Maîtrises Python"].category == "technical"
    assert by_name["RAG"].category == "technical"


def _candidate() -> CandidateSnapshot:
    return CandidateSnapshot(
        id="cand-1",
        location="Montpellier, France",
        skills=(CandidateSkillFact("skill-python", "Python", "python", None),),
        experience=(),
        education=(),
        projects=(),
        evidence=(),
        preferences=PreferenceFact(languages=("French",)),
    )


def test_unverified_required_skill_lowers_technical_score() -> None:
    job = JobSnapshot(
        id="job-1",
        title="Stage Data IA",
        country="FR",
        location_text="Paris",
        work_arrangement=None,
        contract_type="internship",
        seniority="intern",
        salary_min=None,
        salary_max=None,
        salary_currency=None,
        salary_period=None,
        language_requirements=(),
        requirements=(
            RequirementFact("Python", "python", "required", "technical"),
            RequirementFact("Kubernetes", "kubernetes", "required", "technical"),
        ),
        description_hash="audit",
    )
    result = score_match(_candidate(), job)
    assert result.score_breakdown["technical_skills"] == 50.0
    kubernetes = next(
        item for item in result.requirement_matches if item["original_wording"] == "Kubernetes"
    )
    assert kubernetes["skill_status"] == "confirmed_missing"
    assert "Kubernetes" in result.missing_required_skills
    python = next(
        item for item in result.requirement_matches if item["original_wording"] == "Python"
    )
    assert python["relationship"] == "equivalent"
    assert python["full_skill_match"] is True


def test_location_only_match_is_not_a_strong_technical_fit() -> None:
    job = JobSnapshot(
        id="job-2",
        title="Senior AI Engineer",
        country="FR",
        location_text="Montpellier, France",
        work_arrangement=None,
        contract_type=None,
        seniority="senior",
        salary_min=None,
        salary_max=None,
        salary_currency=None,
        salary_period=None,
        language_requirements=(),
        requirements=(
            RequirementFact(
                "Python proficiency, RAG and LLMs",
                "python proficiency, rag and llms",
                "required",
                "experience",
            ),
        ),
        description_hash="location-only",
    )
    result = score_match(_candidate(), job)
    assert result.score_breakdown["technical_skills"] is None
    assert result.score_breakdown["location_contract"] == 100.0
    assert result.overall_score is None
    assert result.compatibility_status == "insufficient_evidence"
    assert result.recommendation == "insufficient_evidence"
    assert any("insufficient evidence" in item for item in result.unknowns)


def test_maitrise_de_python_still_full_match() -> None:
    job = JobSnapshot(
        id="job-3",
        title="Stage Data IA",
        country="FR",
        location_text="Paris",
        work_arrangement=None,
        contract_type="internship",
        seniority="intern",
        salary_min=None,
        salary_max=None,
        salary_currency=None,
        salary_period=None,
        language_requirements=(),
        requirements=(
            RequirementFact("Maîtrise de Python", "maîtrise de python", "required", "technical"),
        ),
        description_hash="semantic",
    )
    result = score_match(_candidate(), job)
    match = result.requirement_matches[0]
    assert match["relationship"] == "equivalent"
    assert match["full_skill_match"] is True
    assert match["candidate_skill"] == "Python"
    assert result.score_breakdown["technical_skills"] == 100.0
    assert result.scoring_version == "2.0"
