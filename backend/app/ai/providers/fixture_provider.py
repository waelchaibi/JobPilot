from typing import Any

from app.ai.evaluation.fixtures import fixture_by_description
from app.ai.providers.base import (
    LLMProviderError,
    ProviderUsage,
    StructuredGeneration,
    StructuredGenerationRequest,
)

UNKNOWN_OUTPUT: dict[str, Any] = {
    "title": None,
    "company_name": None,
    "location_text": None,
    "country": None,
    "work_arrangement": None,
    "contract_type": None,
    "seniority": None,
    "salary_min": None,
    "salary_max": None,
    "salary_currency": None,
    "salary_period": None,
    "language_requirements": None,
    "requirements": [],
}


class FixtureProvider:
    """Deterministic local provider used by tests, CI, and development without an API key."""

    name = "fixture"

    def generate_structured(self, request: StructuredGenerationRequest) -> StructuredGeneration:
        fixture = fixture_by_description(request.untrusted_text)
        if fixture is not None and request.attempt_number <= fixture.fail_attempts:
            raise LLMProviderError(
                "FIXTURE_FORCED_FAILURE",
                "The local fixture provider forced this extraction to fail.",
            )
        data = fixture.output if fixture is not None else UNKNOWN_OUTPUT
        return StructuredGeneration(
            data=dict(data),
            raw_text="",
            model_name="fixture",
            model_version="1",
            usage=ProviderUsage(),
        )
