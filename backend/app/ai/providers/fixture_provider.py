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


def _evidence_blob(context: dict[str, Any]) -> str:
    evidence = context.get("evidence") or []
    parts = []
    for item in evidence:
        if isinstance(item, dict):
            parts.append(str(item.get("label") or ""))
            parts.append(str(item.get("text") or ""))
        else:
            parts.append(str(item))
    return " ".join(parts).lower()


def _draft_from_context(context: dict[str, Any]) -> dict[str, Any]:
    evidence = [item for item in (context.get("evidence") or []) if isinstance(item, dict)]
    requirements = [item for item in (context.get("requirements") or []) if isinstance(item, dict)]
    job_title = context.get("job_title") or "the advertised role"
    company = context.get("company_name") or "the employer"
    blob = _evidence_blob(context)

    cv_lines = ["CV suggestions based only on candidate profile evidence:"]
    claims: list[dict[str, Any]] = []
    suggestions: list[str] = []
    if not evidence:
        cv_lines.append("No profile evidence is available. Do not add unstated candidate facts.")
        suggestions.append("Add profile evidence before tailoring this CV.")
    for item in evidence:
        label = str(item.get("label") or "").strip()
        text = str(item.get("text") or label).strip()
        entity_type = str(item.get("entity_type") or "other")
        if not text:
            continue
        line = f"- {entity_type}: {text}"
        cv_lines.append(line)
        if entity_type in {"skill", "experience", "education", "project", "evidence", "profile"}:
            claim_text = f"Candidate evidence: {text}"
            allowed_kinds = {
                "skill",
                "experience",
                "education",
                "project",
                "result",
                "qualification",
                "language",
                "date",
                "title",
            }
            claims.append(
                {
                    "claim_text": claim_text,
                    "claim_kind": entity_type if entity_type in allowed_kinds else "other",
                    "cited_evidence_ids": [str(item.get("id"))] if item.get("id") else [],
                }
            )
            suggestions.append(f"Keep the documented {entity_type} fact: {label or text}.")

    cover_lines = [
        f"I am writing to apply for {job_title} at {company}.",
        "The statements below use only facts from the candidate profile.",
    ]
    for item in evidence:
        if item.get("entity_type") == "skill" and item.get("label"):
            sentence = f"I have experience with {item['label']}."
            cover_lines.append(sentence)
            claims.append(
                {
                    "claim_text": sentence,
                    "claim_kind": "skill",
                    "cited_evidence_ids": [str(item.get("id"))] if item.get("id") else [],
                }
            )

    missing_requirement = None
    for requirement in requirements:
        name = str(requirement.get("name") or "").strip()
        if name and name.lower() not in blob:
            missing_requirement = name
            break
    if missing_requirement is None:
        description = str(context.get("job_description") or "")
        for token in ("Kubernetes", "Rust", "Go", "Scala"):
            if token.lower() in description.lower() and token.lower() not in blob:
                missing_requirement = token
                break
    if missing_requirement:
        # Intentionally echo a job requirement the profile does not support so the
        # claim checker can flag it. This is a local fixture behaviour for review.
        unsupported = f"I have experience with {missing_requirement}."
        cover_lines.append(unsupported)
        claims.append(
            {
                "claim_text": unsupported,
                "claim_kind": "skill",
                "cited_evidence_ids": [],
            }
        )

    cover_lines.append("This draft is for candidate review and has not been submitted.")
    return {
        "cv_title": f"Tailored CV draft for {job_title}",
        "cv_body": "\n".join(cv_lines),
        "cover_letter_title": f"Cover letter draft for {job_title}",
        "cover_letter_body": "\n".join(cover_lines),
        "cv_suggestions": suggestions or ["Use only documented profile evidence in the CV."],
        "claims": claims,
    }


class FixtureProvider:
    """Deterministic local provider used by tests, CI, and development without an API key."""

    name = "fixture"

    def generate_structured(self, request: StructuredGenerationRequest) -> StructuredGeneration:
        if (
            request.purpose == "draft_application"
            or request.schema.__name__ == "ApplicationDraftResult"
        ):
            return StructuredGeneration(
                data=_draft_from_context(request.context),
                raw_text="",
                model_name="fixture",
                model_version="1",
                usage=ProviderUsage(),
            )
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
