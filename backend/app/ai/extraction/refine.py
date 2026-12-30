"""Keep job benefits and soft duties out of required technical skills.

A stated skill such as Python, RAG, or LLM stays a technical requirement even
when the model stored the sentence as experience. The original wording is kept.
"""

from __future__ import annotations

import re

from app.ai.extraction.schema import ExtractedRequirement, JobExtractionResult
from app.modules.matching.concepts import interpret_skill_text

_BENEFIT = re.compile(
    r"\b(tickets?(?:\s+restaurant)?|meal(?:\s+vouchers?|\s+card)?|swile|"
    r"carte\s+restaurant|titres?(?:\s+restaurant)?|remboursement|"
    r"transport|mutuelle|prévoyance|prevoyance|rtt|congés|conges|"
    r"navigo|prime|bonus annuel|intéressement|interessement|"
    r"macbook|laptop|equipment|hardware|internship\s+allowance|allowance|"
    r"internship\s+package|\bpackage\s+with\s+hardware\b|"
    r"what we offer|ce que nous offrons)\b",
    re.I,
)
_LANGUAGE = re.compile(
    r"\b(english|french|anglais|français|francais|german|allemand|spanish|espagnol)\b",
    re.I,
)
_COMPANY_TENURE = re.compile(
    r"\b(for over|depuis plus de|more than)\s+\d+\s+(years?|ans)\b",
    re.I,
)
_SOFT = re.compile(
    r"\b(blog|associati(?:f|ve|ves)|esprit d['’ ]équipe|team spirit|"
    r"soft skills?|curiosit[ée]|passion|motivation|bienveillance)\b",
    re.I,
)
_TECH_HINT = re.compile(
    r"\b(python|java|javascript|typescript|sql|postgresql|rag|llms?|"
    r"nlp|spark|pyspark|hadoop|docker|fastapi|pytorch|tensorflow|"
    r"langchain|chromadb|machine learning|deep learning|mlflow)\b",
    re.I,
)
_SKILL_WORDING = re.compile(
    r"(ma[iî]tris|connaissance|proficiency|proficient|experience with|"
    r"expérience (?:en|avec|de)|skill|requis|required|must)",
    re.I,
)
_INVALID_EDUCATION_LABELS = frozenset(
    {"not", "n/a", "na", "none", "unknown", "aucun", "non", "n/a."}
)


def _is_benefit_or_soft(name: str, evidence: str | None) -> bool:
    blob = f"{name} {evidence or ''}"
    if _TECH_HINT.search(name) and not _BENEFIT.search(name):
        return False
    return bool(_BENEFIT.search(blob) or _SOFT.search(name))


def _stated_technical_skill(name: str, evidence: str | None) -> bool:
    concept = interpret_skill_text(name)
    if concept.canonical or concept.mentioned_skills:
        return True
    blob = f"{name} {evidence or ''}"
    hinted = _TECH_HINT.search(blob) and (
        _SKILL_WORDING.search(blob) or _TECH_HINT.search(name)
    )
    return bool(hinted)


def _invalid_education_label(name: str) -> bool:
    cleaned = " ".join((name or "").lower().split())
    return cleaned in _INVALID_EDUCATION_LABELS or len(cleaned) <= 2


def refine_job_requirements(
    result: JobExtractionResult, description: str | None = None
) -> JobExtractionResult:
    refined: list[ExtractedRequirement] = []
    seen_technical: set[str] = set()
    education_text = (result.education_requirements or "").strip()
    if _invalid_education_label(education_text):
        result = result.model_copy(update={"education_requirements": None})
    for item in result.requirements:
        if item.category == "education" and _invalid_education_label(item.name):
            continue
        category = item.category
        requirement_type = item.requirement_type
        blob = f"{item.name} {item.evidence_text or ''}"
        if _LANGUAGE.search(item.name) and category == "technical":
            category = "language"
        if _is_benefit_or_soft(item.name, item.evidence_text):
            category = "other"
            if requirement_type == "required":
                requirement_type = "preferred"
        elif _COMPANY_TENURE.search(blob) and category == "experience":
            category = "other"
        elif (
            _LANGUAGE.search(item.name)
            and len(item.name.split()) <= 4
            and not _TECH_HINT.search(item.name)
        ):
            category = "language"
        elif category in {"experience", "other"} and _stated_technical_skill(
            item.name, item.evidence_text
        ):
            category = "technical"
        updated = item.model_copy(
            update={"category": category, "requirement_type": requirement_type}
        )
        refined.append(updated)
        if updated.category == "technical":
            seen_technical.add((updated.normalized_name or updated.name).lower())

    text = description or ""
    for match in re.finditer(
        r"(ma[iî]trises?\s+(?:de\s+|du\s+|des\s+)?[A-Za-zÀ-ÿ0-9+#.]{2,40})",
        text,
        re.I,
    ):
        phrase = " ".join(match.group(1).split())
        concept = interpret_skill_text(phrase)
        key = (concept.canonical or phrase).lower()
        if key in seen_technical or phrase.lower() in seen_technical:
            continue
        if not (concept.canonical or concept.mentioned_skills or _TECH_HINT.search(phrase)):
            continue
        refined.append(
            ExtractedRequirement(
                name=phrase[:255],
                normalized_name=" ".join(phrase.lower().split())[:255],
                requirement_type="required",
                category="technical",
                evidence_text=phrase[:2000],
                confidence=0.7,
            )
        )
        seen_technical.add(key)
        seen_technical.add(phrase.lower())

    result.requirements = refined
    return result
