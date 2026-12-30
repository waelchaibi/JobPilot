"""Map portal fields to verified profile, preparation answers, and documents."""

from __future__ import annotations

from typing import Any

from app.ai.execution.schema import FormFieldClassification
from app.ai.prompts.loader import (
    load_classify_form_field_prompt,
    render_classify_form_field_user_prompt,
)
from app.ai.providers.base import LLMProviderError, StructuredGenerationRequest
from app.ai.providers.factory import get_llm_provider
from app.modules.execution.adapters.protocol import FormField
from app.modules.preparation.questions import SALARY_KEY, START_KEY
from app.modules.profile.models import CandidateProfile

WORK_AUTH_KEY = "work_authorization"

FIELD_ALIASES = {
    "full_name": "full_name",
    "name": "full_name",
    "email": "email",
    "phone": "phone",
    "location": "location",
    "tailored_cv": "tailored_cv",
    "cv": "tailored_cv",
    "resume": "tailored_cv",
    "cover_letter": "cover_letter",
    "salary_expectation": "salary_expectation",
    "salary": "salary_expectation",
    "start_date": "start_date",
    "availability": "start_date",
    "work_authorization": "work_authorization",
    "work_authorisation": "work_authorization",
}


def _norm(value: str) -> str:
    return " ".join(value.lower().replace("_", " ").replace("-", " ").split())


def deterministic_key(field: FormField) -> str | None:
    for candidate in (field.field_key, field.name, field.label):
        key = FIELD_ALIASES.get(_norm(candidate).replace(" ", "_"))
        if key:
            return key
        compact = _norm(candidate)
        if compact in {"full name", "email", "phone", "location"}:
            return compact.replace(" ", "_") if compact != "full name" else "full_name"
        if "salary" in compact:
            return "salary_expectation"
        if "start date" in compact or "availability" in compact:
            return "start_date"
        if "work authorization" in compact or "work authorisation" in compact:
            return "work_authorization"
        if "cover letter" in compact:
            return "cover_letter"
        if "tailored cv" in compact or compact in {"cv", "resume"}:
            return "tailored_cv"
    return None


def classify_label(label: str) -> str | None:
    provider = get_llm_provider()
    request = StructuredGenerationRequest(
        system_prompt=load_classify_form_field_prompt(),
        user_prompt=render_classify_form_field_user_prompt(label),
        schema=FormFieldClassification,
        timeout_seconds=20,
        untrusted_text=label,
        purpose="classify_form_field",
        context={"label": label},
    )
    result = provider.generate_structured(request)
    parsed = FormFieldClassification.model_validate(result.data)
    key = parsed.canonical_key
    if key in FIELD_ALIASES.values() or key in {
        "full_name",
        "email",
        "phone",
        "location",
        "tailored_cv",
        "cover_letter",
        "salary_expectation",
        "start_date",
        "work_authorization",
    }:
        return key
    return None


def _salary_from_profile(profile: CandidateProfile) -> str | None:
    prefs = profile.preferences
    if prefs is None:
        return None
    if prefs.salary_min is None and prefs.salary_max is None:
        return None
    currency = prefs.salary_currency or ""
    if prefs.salary_min is not None and prefs.salary_max is not None:
        return f"{prefs.salary_min}-{prefs.salary_max} {currency}".strip()
    if prefs.salary_min is not None:
        return f"{prefs.salary_min} {currency}".strip()
    return f"{prefs.salary_max} {currency}".strip()


def _answer_map(answers: list[dict[str, Any]]) -> dict[str, str]:
    mapped: dict[str, str] = {}
    for item in answers:
        status = item.get("status")
        text = (item.get("answer_text") or "").strip()
        if status in {"answered_from_profile", "answered_by_user"} and text:
            mapped[str(item.get("question_key"))] = text
    return mapped


def map_fields(
    fields: list[FormField],
    *,
    profile: CandidateProfile,
    preparation_answers: list[dict[str, Any]],
    intervention_answers: dict[str, str],
    tailored_cv_name: str | None,
    cover_letter_name: str | None,
) -> list[dict[str, Any]]:
    answers = _answer_map(preparation_answers)
    answers.update({key: value for key, value in intervention_answers.items() if value})
    mappings: list[dict[str, Any]] = []
    for field in fields:
        canonical = deterministic_key(field)
        if canonical is None:
            try:
                canonical = classify_label(field.label)
            except LLMProviderError:
                raise
        source_kind = None
        source_ref = None
        value = None
        if canonical == "full_name" and profile.full_name:
            value, source_kind, source_ref = profile.full_name, "profile", "profile:full_name"
        elif canonical == "email" and profile.email:
            value, source_kind, source_ref = profile.email, "profile", "profile:email"
        elif canonical == "phone" and profile.phone:
            value, source_kind, source_ref = profile.phone, "profile", "profile:phone"
        elif canonical == "location" and profile.location:
            value, source_kind, source_ref = profile.location, "profile", "profile:location"
        elif canonical == "salary_expectation":
            if answers.get(SALARY_KEY):
                value, source_kind, source_ref = (
                    answers[SALARY_KEY],
                    "preparation_answer"
                    if SALARY_KEY not in intervention_answers
                    else "user_intervention",
                    SALARY_KEY,
                )
            else:
                salary = _salary_from_profile(profile)
                if salary:
                    value, source_kind, source_ref = salary, "preference", "preference:salary"
        elif canonical == "start_date" and answers.get(START_KEY):
            value, source_kind, source_ref = answers[START_KEY], "preparation_answer", START_KEY
            if START_KEY in intervention_answers:
                source_kind = "user_intervention"
        elif canonical == WORK_AUTH_KEY and answers.get(WORK_AUTH_KEY):
            value = answers[WORK_AUTH_KEY]
            source_kind = (
                "user_intervention"
                if WORK_AUTH_KEY in intervention_answers
                else "preparation_answer"
            )
            source_ref = WORK_AUTH_KEY
        elif canonical == "tailored_cv" and tailored_cv_name:
            value, source_kind, source_ref = tailored_cv_name, "document", "tailored_cv"
        elif canonical == "cover_letter" and cover_letter_name:
            value, source_kind, source_ref = cover_letter_name, "document", "cover_letter"

        if value:
            status = "verified"
        elif field.required:
            status = "unresolved"
        else:
            status = "skipped_optional"
        mappings.append(
            {
                "field_key": field.field_key,
                "field_label": field.label,
                "canonical_key": canonical,
                "status": status,
                "source_kind": source_kind,
                "source_ref": source_ref,
                "value_present": bool(value),
                "mapped_value": value,
                "required": field.required,
                "field_type": field.field_type,
            }
        )
    return mappings


def unresolved_required(mappings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        item
        for item in mappings
        if item.get("required") and item.get("status") == "unresolved"
    ]
