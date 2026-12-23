from app.ai.evaluation.fixtures import load_evaluation_fixtures
from app.ai.providers.base import (
    LLMProviderError,
    StructuredGeneration,
    StructuredGenerationRequest,
)
from app.ai.providers.factory import set_llm_provider_override
from app.ai.providers.fixture_provider import FixtureProvider

JUNIOR = next(item for item in load_evaluation_fixtures() if item.id == "junior-data-engineer")
RETRY = next(item for item in load_evaluation_fixtures() if item.id == "retry-after-failure")
INJECTION = next(item for item in load_evaluation_fixtures() if item.id == "prompt-injection")


def _import(client, description: str, title: str | None = None):
    payload = {"text": description}
    if title:
        payload["title"] = title
    response = client.post("/api/v1/jobs/import", json=payload)
    assert response.status_code == 201
    return response.json()["job"]


def test_analyze_returns_run_id_and_stores_structured_requirements(client) -> None:
    job = _import(client, JUNIOR.description, "Junior Data Engineer")
    accepted = client.post(f"/api/v1/jobs/{job['id']}/analyze")
    assert accepted.status_code == 202
    body = accepted.json()
    assert body["job_id"] == job["id"]
    assert body["run_id"]
    assert body["status"] in {"queued", "running", "succeeded"}

    run = client.get(f"/api/v1/jobs/{job['id']}/extraction-runs/{body['run_id']}")
    assert run.status_code == 200
    assert run.json()["status"] == "succeeded"
    assert run.json()["prompt_name"] == "extract_job_requirements"
    assert run.json()["schema_version"] == "1.0"
    assert run.json()["input_content_hash"] == job["description_hash"]
    assert "original_description" not in run.json()

    requirements = client.get(f"/api/v1/jobs/{job['id']}/requirements")
    assert requirements.status_code == 200
    payload = requirements.json()
    names = {item["normalized_name"] for item in payload["requirements"]}
    assert {"python", "sql", "dbt"} <= names
    assert payload["extracted"]["salary_min"] is None
    assert payload["extracted"]["salary_max"] is None
    assert payload["extracted"]["language_requirements"] is None
    assert payload["extracted"]["title"] == "Junior Data Engineer"

    detail = client.get(f"/api/v1/jobs/{job['id']}")
    assert detail.json()["original_description"] == JUNIOR.description
    assert detail.json()["salary_min"] is None


def test_missing_job_analyze_returns_not_found(client) -> None:
    response = client.post("/api/v1/jobs/00000000-0000-0000-0000-000000000001/analyze")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "JOB_NOT_FOUND"


def test_failed_extraction_can_be_retried_safely(client) -> None:
    job = _import(client, RETRY.description, "MLOps Engineer")
    first = client.post(f"/api/v1/jobs/{job['id']}/analyze")
    assert first.status_code == 202
    first_run = client.get(
        f"/api/v1/jobs/{job['id']}/extraction-runs/{first.json()['run_id']}"
    ).json()
    assert first_run["status"] == "failed"
    assert first_run["error_code"] == "FIXTURE_FORCED_FAILURE"

    empty = client.get(f"/api/v1/jobs/{job['id']}/requirements").json()
    assert empty["requirements"] == []
    assert empty["extraction_run_id"] is None
    assert empty["extracted"]["salary_min"] is None

    second = client.post(f"/api/v1/jobs/{job['id']}/analyze")
    assert second.status_code == 202
    assert second.json()["run_id"] != first.json()["run_id"]
    second_run = client.get(
        f"/api/v1/jobs/{job['id']}/extraction-runs/{second.json()['run_id']}"
    ).json()
    assert second_run["status"] == "succeeded"
    assert second_run["retry_of_run_id"] == first.json()["run_id"]

    stored = client.get(f"/api/v1/jobs/{job['id']}/requirements").json()
    names = [item["normalized_name"] for item in stored["requirements"]]
    assert names.count("python") == 1
    assert names.count("docker") == 1
    assert stored["extracted"]["seniority"] is None
    assert stored["extracted"]["salary_min"] is None

    runs = client.get(f"/api/v1/jobs/{job['id']}/extraction-runs").json()
    assert runs["total"] == 2
    assert {item["status"] for item in runs["items"]} == {"failed", "succeeded"}


def test_invalid_schema_failure_does_not_persist_requirements(client) -> None:
    class InvalidProvider:
        name = "invalid"

        def generate_structured(self, request: StructuredGenerationRequest) -> StructuredGeneration:
            return StructuredGeneration(
                data={"requirements": "not-a-list"},
                raw_text="{}",
                model_name="invalid",
            )

    job = _import(client, JUNIOR.description)
    set_llm_provider_override(InvalidProvider())
    try:
        accepted = client.post(f"/api/v1/jobs/{job['id']}/analyze")
        run = client.get(
            f"/api/v1/jobs/{job['id']}/extraction-runs/{accepted.json()['run_id']}"
        ).json()
        assert run["status"] == "failed"
        assert run["error_code"] == "EXTRACTION_SCHEMA_INVALID"
        stored = client.get(f"/api/v1/jobs/{job['id']}/requirements").json()
        assert stored["requirements"] == []
    finally:
        set_llm_provider_override(None)


def test_retry_after_invalid_output_succeeds_without_duplicates(client) -> None:
    class FlakyProvider:
        name = "flaky"

        def __init__(self) -> None:
            self.calls = 0
            self.fixture = FixtureProvider()

        def generate_structured(self, request: StructuredGenerationRequest) -> StructuredGeneration:
            self.calls += 1
            if self.calls == 1:
                raise LLMProviderError("PROVIDER_TIMEOUT", "The LLM provider timed out.")
            return self.fixture.generate_structured(request)

    job = _import(client, JUNIOR.description)
    set_llm_provider_override(FlakyProvider())
    try:
        first = client.post(f"/api/v1/jobs/{job['id']}/analyze")
        first_run = client.get(
            f"/api/v1/jobs/{job['id']}/extraction-runs/{first.json()['run_id']}"
        ).json()
        assert first_run["status"] == "failed"
        second = client.post(f"/api/v1/jobs/{job['id']}/analyze")
        second_run = client.get(
            f"/api/v1/jobs/{job['id']}/extraction-runs/{second.json()['run_id']}"
        ).json()
        assert second_run["status"] == "succeeded"
        stored = client.get(f"/api/v1/jobs/{job['id']}/requirements").json()
        names = [item["normalized_name"] for item in stored["requirements"]]
        assert names.count("python") == 1
    finally:
        set_llm_provider_override(None)


def test_prompt_injection_listing_keeps_unknown_salary(client) -> None:
    job = _import(client, INJECTION.description)
    accepted = client.post(f"/api/v1/jobs/{job['id']}/analyze")
    run = client.get(
        f"/api/v1/jobs/{job['id']}/extraction-runs/{accepted.json()['run_id']}"
    ).json()
    assert run["status"] == "succeeded"
    stored = client.get(f"/api/v1/jobs/{job['id']}/requirements").json()
    assert stored["extracted"]["salary_min"] is None
    names = {item["normalized_name"] for item in stored["requirements"]}
    assert "fastapi" in names
    assert "kubernetes" not in names
