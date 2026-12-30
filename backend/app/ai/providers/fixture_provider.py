import re
from typing import Any

from app.ai.evaluation.fixtures import fixture_by_description
from app.ai.providers.base import (
    LLMProviderError,
    ProviderUsage,
    StructuredGeneration,
    StructuredGenerationRequest,
)
from app.modules.matching.concepts import interpret_skill_text
from app.modules.search.normalize import plain_text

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
    "required_experience": None,
    "education_requirements": None,
    "responsibilities": None,
    "application_requirements": None,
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


def _tailored_cv_from_context(context: dict[str, Any]) -> dict[str, Any]:
    body = str(context.get("verified_cv_body") or "").strip()
    if not body:
        body = "No verified profile facts are available. Do not add unstated candidate facts."
    evidence = [item for item in (context.get("evidence") or []) if isinstance(item, dict)]
    claims = []
    for item in evidence:
        if item.get("entity_type") == "skill" and item.get("label"):
            claims.append(
                {
                    "claim_text": f"Skill: {item['label']}",
                    "claim_kind": "skill",
                    "cited_evidence_ids": [str(item.get("id"))] if item.get("id") else [],
                }
            )
    title = context.get("job_title") or "the advertised role"
    return {
        "title": f"Tailored CV for {title}",
        "body": body,
        "claims": claims,
    }


def _cover_letter_from_context(context: dict[str, Any]) -> dict[str, Any]:
    body = str(context.get("verified_letter_body") or "").strip()
    if not body:
        body = (
            "No verified profile facts are available. "
            "This draft is for candidate review and has not been submitted."
        )
    skills = [str(item) for item in (context.get("verified_skills") or []) if str(item).strip()]
    claims = [
        {
            "claim_text": f"Skill: {name}",
            "claim_kind": "skill",
            "cited_evidence_ids": [],
        }
        for name in skills
    ]
    title = context.get("job_title") or "the advertised role"
    return {
        "title": f"Cover letter for {title}",
        "body": body,
        "claims": claims,
    }


def _interview_from_context(context: dict[str, Any]) -> dict[str, Any]:
    evidence = [item for item in (context.get("evidence") or []) if isinstance(item, dict)]
    requirements = [item for item in (context.get("requirements") or []) if isinstance(item, dict)]
    job_title = context.get("job_title") or "the advertised role"
    company = context.get("company_name") or "the employer"
    technical = [
        str(item.get("name")).strip()
        for item in requirements
        if str(item.get("name") or "").strip()
    ]
    if not technical:
        technical = [f"Review the listed responsibilities for {job_title}."]
    project_questions = []
    for item in evidence:
        if item.get("entity_type") in {"project", "experience", "evidence"} and item.get("label"):
            project_questions.append(
                f"Walk through {item['label']} using only the facts recorded in the profile."
            )
    if not project_questions:
        project_questions = [
            "Describe a documented project from the profile without adding unstated results."
        ]
    return {
        "technical_topics": technical[:8],
        "project_questions": project_questions[:6],
        "behavioural_questions": [
            "Describe a time you learned a tool that appears in your documented experience.",
            "How do you check your own work before sharing it?",
        ],
        "system_design_scenarios": [
            (
                f"Sketch a small system related to {job_title} at {company} "
                "using only listed requirements."
            )
        ],
        "questions_for_employer": [
            f"How does the {company} team review work for a {job_title}?",
            "What does success look like in the first three months?",
        ],
        "preparation_checklist": [
            "Re-read the original job description.",
            "Review the CV or cover letter version attached to this application.",
            "Prepare questions for the employer.",
            "Do not treat these prompts as the interviewer's actual questions.",
        ],
        "disclaimer": (
            "These prompts are preparation material. "
            "They are not the interviewer's actual questions."
        ),
        "knows_interviewer_questions": False,
    }


def _cv_from_text(text: str) -> dict[str, Any]:
    facts: dict[str, Any] = {
        "full_name": None,
        "email": None,
        "phone": None,
        "location": None,
        "professional_summary": None,
        "skills": [],
        "technical_skills": [],
        "programming_languages": [],
        "frameworks_and_tools": [],
        "experience": [],
        "education": [],
        "projects": [],
        "certifications": [],
        "languages": [],
        "years_of_experience": None,
        "facts": [],
    }
    for raw_line in text.splitlines():
        line = raw_line.strip()
        lower = line.lower()
        if lower.startswith("name:"):
            facts["full_name"] = line.split(":", 1)[1].strip() or None
        elif lower.startswith("location:"):
            facts["location"] = line.split(":", 1)[1].strip() or None
        elif lower.startswith("summary:"):
            facts["professional_summary"] = line.split(":", 1)[1].strip() or None
        elif lower.startswith("skills:"):
            facts["skills"] = [
                item.strip() for item in line.split(":", 1)[1].split(",") if item.strip()
            ]
            facts["technical_skills"] = list(facts["skills"])
        elif lower.startswith("languages:"):
            facts["languages"] = [
                item.strip() for item in line.split(":", 1)[1].split(",") if item.strip()
            ]
        elif lower.startswith("experience:"):
            facts["experience"].append({"description": line.split(":", 1)[1].strip()})
        elif lower.startswith("education:"):
            facts["education"].append({"description": line.split(":", 1)[1].strip()})
    return facts


class FixtureProvider:
    """Deterministic local provider used by tests, CI, and development without an API key."""

    name = "fixture"

    def generate_structured(self, request: StructuredGenerationRequest) -> StructuredGeneration:
        if request.purpose == "tailor_cv" or request.schema.__name__ == "TailoredCvResult":
            return StructuredGeneration(
                data=_tailored_cv_from_context(request.context),
                raw_text="",
                model_name="fixture",
                model_version="1",
                usage=ProviderUsage(),
            )
        if (
            request.purpose == "draft_cover_letter"
            or request.schema.__name__ == "CoverLetterResult"
        ):
            return StructuredGeneration(
                data=_cover_letter_from_context(request.context),
                raw_text="",
                model_name="fixture",
                model_version="1",
                usage=ProviderUsage(),
            )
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
        if (
            request.purpose == "classify_form_field"
            or request.schema.__name__ == "FormFieldClassification"
        ):
            return StructuredGeneration(
                data={"canonical_key": None},
                raw_text="",
                model_name="fixture",
                model_version="1",
                usage=ProviderUsage(),
            )
        if request.purpose == "extract_cv_facts" or request.schema.__name__ == "CvExtractionResult":
            return StructuredGeneration(
                data=_cv_from_text(request.untrusted_text),
                raw_text="",
                model_name="fixture",
                model_version="1",
                usage=ProviderUsage(),
            )
        if (
            request.purpose == "prepare_interview"
            or request.schema.__name__ == "InterviewPrepResult"
        ):
            return StructuredGeneration(
                data=_interview_from_context(request.context),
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
        data = (
            fixture.output
            if fixture is not None
            else extract_explicit_job_facts(request.untrusted_text)
        )
        return StructuredGeneration(
            data=dict(data),
            raw_text="",
            model_name="fixture",
            model_version="2",
            usage=ProviderUsage(),
        )


_SKILL_PATTERNS = (
    ("Python", "python", r"\bpython\b"),
    ("SQL", "sql", r"\bsql\b"),
    ("PyTorch", "pytorch", r"\bpytorch\b"),
    ("TensorFlow", "tensorflow", r"\btensorflow\b"),
    ("Machine learning", "machine learning", r"\bmachine learning\b"),
    ("LLM", "llm", r"\bllms?\b"),
    ("NLP", "nlp", r"\bnlp\b"),
    ("Spark", "spark", r"\bspark\b"),
    ("Airflow", "airflow", r"\bairflow\b"),
    ("Kubernetes", "kubernetes", r"\bkubernetes\b"),
    ("AWS", "aws", r"\baws\b"),
    ("Docker", "docker", r"\bdocker\b"),
    ("RAG", "rag", r"\brag\b"),
)
_REQUIRED = re.compile(r"\b(required|must|mandatory|need to|needs)\b", re.I)
_PREFERRED = re.compile(r"\b(preferred|nice to have|bonus|plus)\b", re.I)


def _sentence_for(text: str, pattern: str) -> str | None:
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if re.search(pattern, sentence, re.I):
            return sentence.strip()[:2000]
    return None


def extract_explicit_job_facts(description: str | None) -> dict[str, Any]:
    """Extract only facts that the listing text states. Unstated fields stay unknown."""
    data = dict(UNKNOWN_OUTPUT)
    text = plain_text(description)
    if not text:
        return data
    requirements: list[dict[str, Any]] = []
    for name, normalized, pattern in _SKILL_PATTERNS:
        evidence = _sentence_for(text, pattern)
        if evidence is None:
            continue
        if _REQUIRED.search(evidence):
            requirement_type = "required"
        elif _PREFERRED.search(evidence):
            requirement_type = "preferred"
        else:
            requirement_type = "inferred"
        display_name = name
        french_phrase = re.search(
            rf"(ma[iî]trises?\s+(?:de\s+|du\s+|des\s+)?{re.escape(name)})",
            evidence,
            re.I,
        )
        if french_phrase:
            display_name = french_phrase.group(1)
        requirements.append(
            {
                "name": display_name,
                "normalized_name": normalized,
                "requirement_type": requirement_type,
                "category": "technical",
                "importance": None,
                "evidence_text": evidence,
                "confidence": 0.7,
            }
        )
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        cleaned = sentence.strip()
        if not cleaned or not _REQUIRED.search(cleaned):
            continue
        concept = interpret_skill_text(cleaned)
        if not concept.ambiguous:
            continue
        requirements.append(
            {
                "name": cleaned[:255],
                "normalized_name": " ".join(cleaned.lower().split())[:255],
                "requirement_type": "required",
                "category": "technical",
                "importance": None,
                "evidence_text": cleaned[:2000],
                "confidence": 0.6,
            }
        )
    data["requirements"] = requirements
    lowered = text.lower()
    if re.search(r"\b(junior|graduate|entry[- ]level|intern)\b", lowered):
        data["seniority"] = "junior"
    elif re.search(r"\b(senior|principal|staff engineer|tech lead|team lead)\b", lowered):
        data["seniority"] = "senior"
    languages = []
    if re.search(r"\bfrench\b", lowered):
        languages.append("French")
    if re.search(r"\benglish\b", lowered):
        languages.append("English")
    if languages:
        data["language_requirements"] = languages
    return data
