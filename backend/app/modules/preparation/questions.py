"""Application questions. Missing salary or start date stay user input."""

from __future__ import annotations

from typing import Any

from app.modules.profile.models import CandidateProfile

SALARY_KEY = "salary_expectation"
START_KEY = "start_date"


def _salary_answer(profile: CandidateProfile) -> tuple[str | None, str | None]:
    prefs = profile.preferences
    if prefs is None:
        return None, None
    if prefs.salary_min is None and prefs.salary_max is None:
        return None, None
    currency = prefs.salary_currency or ""
    if prefs.salary_min is not None and prefs.salary_max is not None:
        text = f"{prefs.salary_min}-{prefs.salary_max} {currency}".strip()
    elif prefs.salary_min is not None:
        text = f"{prefs.salary_min} {currency}".strip()
    else:
        text = f"{prefs.salary_max} {currency}".strip()
    return text, "preference:salary"


def build_questions(
    profile: CandidateProfile,
    analysis: dict[str, Any],
    previous_answers: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    previous_answers = previous_answers or {}
    questions: list[dict[str, Any]] = []

    salary_text, salary_ref = _salary_answer(profile)
    salary_user = previous_answers.get(SALARY_KEY)
    if salary_user:
        questions.append(
            {
                "question_key": SALARY_KEY,
                "question_text": "Salary expectation",
                "status": "answered_by_user",
                "answer_text": salary_user,
                "source_evidence_ref": None,
            }
        )
    elif salary_text:
        questions.append(
            {
                "question_key": SALARY_KEY,
                "question_text": "Salary expectation",
                "status": "answered_from_profile",
                "answer_text": salary_text,
                "source_evidence_ref": salary_ref,
            }
        )
    else:
        questions.append(
            {
                "question_key": SALARY_KEY,
                "question_text": "Salary expectation",
                "status": "needs_user_input",
                "answer_text": None,
                "source_evidence_ref": None,
            }
        )

    start_user = previous_answers.get(START_KEY)
    if start_user:
        questions.append(
            {
                "question_key": START_KEY,
                "question_text": "Start date or availability",
                "status": "answered_by_user",
                "answer_text": start_user,
                "source_evidence_ref": None,
            }
        )
    else:
        questions.append(
            {
                "question_key": START_KEY,
                "question_text": "Start date or availability",
                "status": "needs_user_input",
                "answer_text": None,
                "source_evidence_ref": None,
            }
        )

    for index, text in enumerate(analysis.get("application_requirements") or []):
        key = f"application_requirement_{index + 1}"
        user_answer = previous_answers.get(key)
        questions.append(
            {
                "question_key": key,
                "question_text": text,
                "status": "answered_by_user" if user_answer else "needs_user_input",
                "answer_text": user_answer,
                "source_evidence_ref": None,
            }
        )
    return questions
