import json
import os

import httpx
import pytest

from app.ai.cv_extraction.schema import CvExtractionResult, classify_cv_extraction
from app.ai.drafting.schema import ApplicationDraftResult
from app.ai.drafting.service import draft_application_materials
from app.ai.extraction.schema import JobExtractionResult
from app.ai.extraction.service import extract_job_requirements
from app.ai.providers.base import LLMProviderError, StructuredGenerationRequest
from app.ai.providers.factory import (
    describe_ai_provider,
    get_llm_provider,
    set_llm_provider_override,
)
from app.ai.providers.ollama_provider import OllamaProvider
from app.config import get_settings
from app.modules.matching.engine import (
    CandidateSkillFact,
    CandidateSnapshot,
    JobSnapshot,
    PreferenceFact,
    RequirementFact,
    score_match,
)
from app.modules.profile.cv import extract_cv_facts

FRENCH_CV_PAYLOAD = {
    "full_name": "Camille Martin",
    "email": "camille.martin@example.com",
    "location": "Lyon, France",
    "professional_summary": "Ingénieure junior spécialisée en données.",
    "programming_languages": ["Python", "SQL"],
    "frameworks_and_tools": ["FastAPI"],
    "experience": [{"job_title": "Stage data", "company": "Atelier Exemple"}],
    "education": [{"degree": "Master informatique", "institution": "Université Exemple"}],
    "languages": ["Français", "Anglais"],
    "skills": ["Python", "SQL", "FastAPI"],
}

ENGLISH_CV_PAYLOAD = {
    "full_name": "Jordan Hale",
    "location": "London, United Kingdom",
    "skills": ["Python", "PostgreSQL", "Docker"],
    "experience": [{"job_title": "Software intern", "company": "Example Ltd"}],
    "education": [{"degree": "BSc Computer Science"}],
    "languages": ["English", "French"],
}

JOB_PAYLOAD = {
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
            "requirement_type": "required",
            "category": "technical",
            "importance": None,
            "evidence_text": "Python is required.",
            "confidence": 0.9,
        },
        {
            "name": "SQL",
            "normalized_name": "sql",
            "requirement_type": "required",
            "category": "technical",
            "importance": None,
            "evidence_text": "SQL is required.",
            "confidence": 0.9,
        },
    ],
}

DRAFT_PAYLOAD = {
    "cv_title": "CV draft",
    "cv_body": "Junior data engineer with Python and SQL.",
    "cover_letter_title": "Cover letter draft",
    "cover_letter_body": "I am applying for the Junior Data Engineer role.",
    "cv_suggestions": [],
    "claims": [
        {
            "claim_text": "Python",
            "claim_kind": "skill",
            "cited_evidence_ids": ["skill-python"],
        }
    ],
}


def _request(
    schema=CvExtractionResult, purpose: str = "extract_cv_facts"
) -> StructuredGenerationRequest:
    return StructuredGenerationRequest(
        system_prompt="sys",
        user_prompt="user",
        schema=schema,
        timeout_seconds=1,
        untrusted_text="CV text",
        purpose=purpose,
    )


def _chat_response(payload: dict, model: str = "llama3.2") -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "model": model,
            "message": {"role": "assistant", "content": json.dumps(payload)},
            "prompt_eval_count": 11,
            "eval_count": 22,
        },
    )


def _provider(handler, **kwargs) -> OllamaProvider:
    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    return OllamaProvider(
        model=kwargs.get("model", "llama3.2"),
        base_url=kwargs.get("base_url", "http://localhost:11434"),
        max_retries=kwargs.get("max_retries", 0),
        client=client,
    )


def test_ollama_provider_requires_model() -> None:
    provider = OllamaProvider(model="", base_url="http://localhost:11434")
    with pytest.raises(LLMProviderError) as exc:
        provider.generate_structured(_request())
    assert exc.value.code == "PROVIDER_MODEL_UNAVAILABLE"


def test_ollama_provider_parses_structured_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/api/chat")
        body = json.loads(request.content)
        assert body["model"] == "llama3.2"
        assert body["stream"] is False
        assert isinstance(body["format"], dict)
        assert "Authorization" not in request.headers
        return _chat_response(FRENCH_CV_PAYLOAD)

    generation = _provider(handler).generate_structured(_request())
    assert generation.data["full_name"] == "Camille Martin"
    assert generation.model_name == "llama3.2"
    assert generation.usage.total_tokens == 33


def test_ollama_unavailable_is_reported() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    with pytest.raises(LLMProviderError) as exc:
        _provider(handler).generate_structured(_request())
    assert exc.value.code == "PROVIDER_UNAVAILABLE"


def test_ollama_timeout_is_reported() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timed out")

    with pytest.raises(LLMProviderError) as exc:
        _provider(handler).generate_structured(_request())
    assert exc.value.code == "PROVIDER_TIMEOUT"


def test_ollama_missing_model_is_configuration_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            404,
            json={"error": "model 'missing-model' not found, try pulling it first"},
        )

    with pytest.raises(LLMProviderError) as exc:
        _provider(handler, model="missing-model").generate_structured(_request())
    assert exc.value.code == "PROVIDER_MODEL_UNAVAILABLE"
    assert "missing-model" in exc.value.message


def test_ollama_invalid_json_is_rejected() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": "not-json"}},
        )

    with pytest.raises(LLMProviderError) as exc:
        _provider(handler).generate_structured(_request())
    assert exc.value.code == "PROVIDER_INVALID_JSON"


def test_ollama_empty_response_is_rejected() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "   "}})

    with pytest.raises(LLMProviderError) as exc:
        _provider(handler).generate_structured(_request())
    assert exc.value.code == "PROVIDER_INVALID_RESPONSE"


def test_factory_selects_ollama_without_falling_back(monkeypatch: pytest.MonkeyPatch) -> None:
    set_llm_provider_override(None)
    monkeypatch.setenv("AI_PROVIDER", "ollama")
    monkeypatch.setenv("AI_MODEL", "llama3.2")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434")
    get_settings.cache_clear()
    provider = get_llm_provider()
    assert provider.name == "ollama"
    assert provider.name != "fixture"
    get_settings.cache_clear()
    set_llm_provider_override(None)


def test_ollama_unavailable_is_not_fixture_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    set_llm_provider_override(None)
    monkeypatch.setenv("AI_PROVIDER", "ollama")
    monkeypatch.setenv("AI_MODEL", "llama3.2")
    get_settings.cache_clear()

    def fake_probe(self, timeout_seconds: float = 8) -> dict:
        return {
            "reachable": False,
            "configured": True,
            "error_kind": "unavailable",
            "detail": "The Ollama provider could not be reached.",
        }

    monkeypatch.setattr(OllamaProvider, "probe", fake_probe)
    snapshot = describe_ai_provider(probe=True)
    assert snapshot["provider"] == "ollama"
    assert snapshot["model"] == "llama3.2"
    assert snapshot["reachable"] is False
    assert snapshot["status"] != "ready"
    dumped = json.dumps(snapshot).lower()
    assert "api_key" not in dumped
    assert "secret" not in dumped
    get_settings.cache_clear()


def test_ollama_probe_reports_model_without_secret() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/api/tags")
        return httpx.Response(200, json={"models": [{"name": "llama3.2:latest"}]})

    result = _provider(handler).probe()
    assert result["reachable"] is True
    assert result["configured"] is True
    assert result["error_kind"] is None
    assert "api_key" not in json.dumps(result)


def test_ollama_probe_missing_model() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": [{"name": "other:latest"}]})

    result = _provider(handler, model="llama3.2").probe()
    assert result["reachable"] is True
    assert result["error_kind"] == "configuration"
    assert "llama3.2" in str(result["detail"])


def test_french_cv_extraction_uses_mocked_ollama() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert "MASTER_CV" in body["messages"][1]["content"]
        return _chat_response(FRENCH_CV_PAYLOAD)

    provider = _provider(handler)
    set_llm_provider_override(provider)
    try:
        document = type(
            "Doc",
            (),
            {"extracted_text": "Camille Martin\nCompétences\nPython", "id": "doc"},
        )()
        result, metadata = extract_cv_facts(document)
        assert metadata["provider"] == "ollama"
        assert result.full_name == "Camille Martin"
        assert "Python" in result.combined_skills()
        assert classify_cv_extraction(result) == "succeeded"
        assert result.professional_summary.startswith("Ingénieure")
    finally:
        set_llm_provider_override(None)


def test_english_cv_extraction_uses_mocked_ollama() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return _chat_response(ENGLISH_CV_PAYLOAD)

    provider = _provider(handler)
    set_llm_provider_override(provider)
    try:
        document = type("Doc", (), {"extracted_text": "Jordan Hale\nSkills\nPython", "id": "doc"})()
        result, metadata = extract_cv_facts(document)
        assert metadata["provider"] == "ollama"
        assert result.full_name == "Jordan Hale"
        assert result.languages == ["English", "French"]
        assert classify_cv_extraction(result) == "succeeded"
    finally:
        set_llm_provider_override(None)


def test_empty_ollama_cv_facts_are_not_succeeded() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return _chat_response({})

    provider = _provider(handler)
    set_llm_provider_override(provider)
    try:
        document = type("Doc", (), {"extracted_text": "Unreadable scan", "id": "doc"})()
        result, _metadata = extract_cv_facts(document)
        assert classify_cv_extraction(result) == "empty"
    finally:
        set_llm_provider_override(None)


def test_invalid_ollama_cv_schema_is_rejected() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return _chat_response({"invented_bonus": True})

    provider = _provider(handler)
    set_llm_provider_override(provider)
    try:
        document = type("Doc", (), {"extracted_text": "Jordan Hale", "id": "doc"})()
        with pytest.raises(LLMProviderError) as exc:
            extract_cv_facts(document)
        assert exc.value.code == "EXTRACTION_SCHEMA_INVALID"
    finally:
        set_llm_provider_override(None)


def test_job_description_analysis_uses_mocked_ollama() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return _chat_response(JOB_PAYLOAD)

    result, metadata = extract_job_requirements(
        _provider(handler),
        "Junior Data Engineer. Python and SQL are required. Salary is not listed.",
    )
    assert metadata["provider"] == "ollama"
    assert result.salary_min is None
    assert result.title == "Junior Data Engineer"
    names = {item.normalized_name for item in result.requirements}
    assert "python" in names
    assert "sql" in names


def test_cover_letter_drafting_uses_mocked_ollama() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert isinstance(body["format"], dict)
        return _chat_response(DRAFT_PAYLOAD)

    result, metadata = draft_application_materials(
        _provider(handler),
        job_description="Junior Data Engineer. Python is required.",
        evidence_block="skill-python: Python",
        context={"evidence": [{"id": "skill-python", "label": "Python"}]},
    )
    assert metadata["provider"] == "ollama"
    assert result.cover_letter_body.startswith("I am applying")
    ApplicationDraftResult.model_validate(result.model_dump())


def test_matching_score_stays_deterministic_after_ollama_interpretation() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        payload = dict(JOB_PAYLOAD)
        payload["overall_score"] = 12
        return _chat_response(payload)

    with pytest.raises(LLMProviderError) as exc:
        extract_job_requirements(_provider(handler), "Python and SQL are required.")
    assert exc.value.code == "EXTRACTION_SCHEMA_INVALID"

    def valid_handler(_request: httpx.Request) -> httpx.Response:
        return _chat_response(JOB_PAYLOAD)

    extracted, _metadata = extract_job_requirements(
        _provider(valid_handler),
        "Python and SQL are required.",
    )
    JobExtractionResult.model_validate(extracted.model_dump())
    candidate = CandidateSnapshot(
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
    job = JobSnapshot(
        id="job-1",
        title=extracted.title,
        country=extracted.country,
        location_text=extracted.location_text,
        work_arrangement=extracted.work_arrangement,
        contract_type=extracted.contract_type,
        seniority=extracted.seniority,
        salary_min=extracted.salary_min,
        salary_max=extracted.salary_max,
        salary_currency=extracted.salary_currency,
        salary_period=extracted.salary_period,
        language_requirements=tuple(extracted.language_requirements or ()),
        requirements=tuple(
            RequirementFact(
                name=item.name,
                normalized_name=item.normalized_name or item.name.lower(),
                requirement_type=item.requirement_type,
                category=item.category,
            )
            for item in extracted.requirements
        ),
        description_hash="ollama-job",
    )
    first = score_match(candidate, job)
    second = score_match(candidate, job)
    assert first.overall_score == second.overall_score
    assert first.overall_score is not None
    assert first.score_is_hiring_probability is False
    assert first.overall_score != 12


@pytest.mark.skipif(
    os.environ.get("OLLAMA_LIVE_TEST") != "1",
    reason="Live Ollama checks stay off unless OLLAMA_LIVE_TEST=1.",
)
def test_live_ollama_probe_opt_in() -> None:
    provider = OllamaProvider(
        model=os.environ.get("AI_MODEL") or "",
        base_url=os.environ.get("OLLAMA_BASE_URL") or "http://localhost:11434",
    )
    result = provider.probe()
    assert "api_key" not in result
    assert result["configured"] is True
