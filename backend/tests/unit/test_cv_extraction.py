from app.ai.cv_extraction.schema import (
    CvExtractionResult,
    classify_cv_extraction,
    normalize_cv_payload,
)
from app.ai.extraction.service import extract_job_requirements
from app.ai.providers.base import StructuredGeneration, StructuredGenerationRequest
from app.ai.providers.factory import set_llm_provider_override
from app.modules.profile.cv import extract_cv_facts

FRENCH_CV = """Camille Martin
Lyon, France
camille.martin@example.com

Profil
Ingénieure junior spécialisée en données.

Compétences
Python, SQL, FastAPI

Expérience
Stage data, Atelier Exemple, 2024
Analyse de données internes.

Formation
Master informatique, Université Exemple

Langues
Français, Anglais
"""

ENGLISH_CV = """Jordan Hale
London, United Kingdom

Professional summary
Junior software engineer focused on APIs.

Skills
Python, PostgreSQL, Docker

Experience
Software intern, Example Ltd
Built internal APIs.

Education
BSc Computer Science, Example University

Languages
English, French
"""


class MockCvProvider:
    name = "xai"

    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def generate_structured(self, request: StructuredGenerationRequest) -> StructuredGeneration:
        return StructuredGeneration(
            data=self.payload,
            raw_text="{}",
            model_name="grok-4.7",
        )


def test_empty_extraction_is_not_succeeded() -> None:
    result = CvExtractionResult.model_validate({})
    assert classify_cv_extraction(result) == "empty"


def test_partial_extraction_when_only_name_is_present() -> None:
    result = CvExtractionResult.model_validate({"full_name": "Camille Martin"})
    assert classify_cv_extraction(result) == "partial"


def test_normalize_cv_payload_merges_skill_lists_without_inventing() -> None:
    payload = normalize_cv_payload(
        {
            "programming_languages": ["Python"],
            "frameworks_and_tools": ["FastAPI"],
            "skills": [],
        }
    )
    assert payload["skills"] == ["Python", "FastAPI"]
    assert "Kubernetes" not in payload["skills"]


def test_french_cv_extraction_uses_mocked_provider() -> None:
    set_llm_provider_override(
        MockCvProvider(
            {
                "full_name": "Camille Martin",
                "email": "camille.martin@example.com",
                "location": "Lyon, France",
                "professional_summary": "Ingénieure junior spécialisée en données.",
                "programming_languages": ["Python", "SQL"],
                "frameworks_and_tools": ["FastAPI"],
                "experience": [{"job_title": "Stage data", "company": "Atelier Exemple"}],
                "education": [
                    {"degree": "Master informatique", "institution": "Université Exemple"}
                ],
                "languages": ["Français", "Anglais"],
                "facts": [
                    {
                        "field": "full_name",
                        "value": "Camille Martin",
                        "origin": "explicit",
                        "evidence_text": "Camille Martin",
                    }
                ],
            }
        )
    )
    try:
        document = type("Doc", (), {"extracted_text": FRENCH_CV, "id": "doc"})()
        result, metadata = extract_cv_facts(document)
        assert metadata["provider"] == "xai"
        assert result.full_name == "Camille Martin"
        assert "Python" in result.combined_skills()
        assert result.experience[0]["company"] == "Atelier Exemple"
        assert classify_cv_extraction(result) == "succeeded"
        assert result.professional_summary.startswith("Ingénieure")
    finally:
        set_llm_provider_override(None)


def test_english_cv_extraction_uses_mocked_provider() -> None:
    set_llm_provider_override(
        MockCvProvider(
            {
                "full_name": "Jordan Hale",
                "location": "London, United Kingdom",
                "skills": ["Python", "PostgreSQL", "Docker"],
                "experience": [{"job_title": "Software intern", "company": "Example Ltd"}],
                "education": [{"degree": "BSc Computer Science"}],
                "languages": ["English", "French"],
            }
        )
    )
    try:
        document = type("Doc", (), {"extracted_text": ENGLISH_CV, "id": "doc"})()
        result, _metadata = extract_cv_facts(document)
        assert result.full_name == "Jordan Hale"
        assert result.languages == ["English", "French"]
        assert classify_cv_extraction(result) == "succeeded"
    finally:
        set_llm_provider_override(None)


def test_invalid_cv_structured_output_is_rejected() -> None:
    set_llm_provider_override(MockCvProvider({"invented_bonus": True}))
    try:
        document = type("Doc", (), {"extracted_text": ENGLISH_CV, "id": "doc"})()
        try:
            extract_cv_facts(document)
            raise AssertionError("invalid output should fail")
        except Exception as exc:
            assert getattr(exc, "code", "") == "EXTRACTION_SCHEMA_INVALID"
    finally:
        set_llm_provider_override(None)


def test_job_description_extraction_keeps_unknown_salary() -> None:
    class JobProvider:
        name = "xai"

        def generate_structured(self, request: StructuredGenerationRequest) -> StructuredGeneration:
            return StructuredGeneration(
                data={
                    "title": "Junior Data Engineer",
                    "company_name": "Example Analytics",
                    "location_text": "Lyon, France",
                    "country": "FR",
                    "work_arrangement": "hybrid",
                    "contract_type": "CDI",
                    "seniority": "junior",
                    "salary_min": None,
                    "salary_max": None,
                    "salary_currency": None,
                    "salary_period": None,
                    "language_requirements": ["French"],
                    "required_experience": "1 year of data work",
                    "education_requirements": None,
                    "responsibilities": ["Build data pipelines"],
                    "application_requirements": None,
                    "requirements": [
                        {
                            "name": "Python",
                            "normalized_name": "python",
                            "requirement_type": "explicit",
                            "category": "technical",
                            "importance": None,
                            "evidence_text": "Python is required.",
                            "confidence": 0.9,
                        }
                    ],
                },
                raw_text="{}",
                model_name="grok-4.7",
            )

    result, metadata = extract_job_requirements(
        JobProvider(),
        "Junior Data Engineer. Python is required. Salary is not listed.",
    )
    assert metadata["provider"] == "xai"
    assert result.salary_min is None
    assert result.requirements[0].requirement_type == "required"
    assert any(item.category == "experience" for item in result.requirements)
    assert result.responsibilities == ["Build data pipelines"]
