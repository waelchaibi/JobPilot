"""Recover CV facts that are present in the source text.

The model may drop skills, projects, or education keys. This pass copies only
wording that already appears in the CV. It does not invent employers, schools,
skills, dates, or language levels.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from app.ai.cv_extraction.schema import CvExtractionResult, CvFactEvidence

_HEADINGS = {
    "competences": "skills",
    "compétences": "skills",
    "skills": "skills",
    "technical skills": "skills",
    "langues": "languages",
    "languages": "languages",
    "experiences": "experience_body",
    "expériences": "experience_body",
    "expérience": "experience_body",
    "experiences professionnelles": "experience_body",
    "experience": "experience_body",
    "formations": "training",
    "formation": "education",
    "education": "education",
    "projets": "projects",
    "projects": "projects",
}

_MONTHS = {
    "janvier": 1,
    "january": 1,
    "fevrier": 2,
    "février": 2,
    "february": 2,
    "mars": 3,
    "march": 3,
    "avril": 4,
    "april": 4,
    "mai": 5,
    "may": 5,
    "juin": 6,
    "june": 6,
    "juillet": 7,
    "july": 7,
    "aout": 8,
    "août": 8,
    "august": 8,
    "septembre": 9,
    "september": 9,
    "octobre": 10,
    "october": 10,
    "novembre": 11,
    "november": 11,
    "decembre": 12,
    "décembre": 12,
    "december": 12,
}

_LEVEL_RE = re.compile(
    r"^(?:niveau\s+)?(?:c2|c1|b2|b1|a2|a1|native|natif|courant|bilingue|fluent)$",
    re.I,
)
_LANGUAGE_RE = re.compile(
    r"^(fran[cç]ais|french|anglais|english|arabe|arabic|espagnol|spanish|"
    r"allemand|german|italien|italian)$",
    re.I,
)
_DURATION_RE = re.compile(
    r"(depuis\s+\w+\s+\d{4}|"
    r"(?:janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|"
    r"septembre|octobre|novembre|décembre|decembre|january|february|march|"
    r"april|may|june|july|august|september|october|november|december)"
    r"\s+\d{4}\s*(?:à|a|to|-)\s*"
    r"(?:janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|"
    r"septembre|octobre|novembre|décembre|decembre|january|february|march|"
    r"april|may|june|july|august|september|october|november|december)"
    r"\s+\d{4})",
    re.I,
)
_SCHOOL_HINT = re.compile(
    r"\b(école|ecole|université|universite|university|institut|esprit|ipeiem|ipssi)\b",
    re.I,
)
_EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I)
_PHONE_RE = re.compile(r"\+\d{1,3}(?:[\s.-]*\d){8,12}")
_PROJECT_START = re.compile(
    r"^(développement d['’]une |developpement d['’]une |conception d['’]une |"
    r"conception d['’]un |development of |design of )",
    re.I,
)
_ICON_RE = re.compile(r"[\ue000-\uf8ff]")


def _clean_line(value: str) -> str:
    text = _ICON_RE.sub(" ", value)
    return " ".join(text.replace("\u00a0", " ").split()).strip()


def _fold_heading(value: str) -> str:
    return _clean_line(value).lower().rstrip(":")


def _lines(text: str) -> list[str]:
    raw = [_clean_line(line) for line in text.splitlines()]
    joined: list[str] = []
    for line in raw:
        if not line:
            continue
        if joined and joined[-1].endswith("-"):
            joined[-1] = joined[-1] + line
        else:
            joined.append(line)
    return joined


def _section_map(lines: list[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"_preamble": []}
    current = "_preamble"
    for line in lines:
        heading = _HEADINGS.get(_fold_heading(line))
        if heading:
            current = heading
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return sections


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        key = item.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        ordered.append(item.strip())
    return ordered


def _appears(text: str, value: str) -> bool:
    return value.strip().lower() in text.lower()


def normalize_languages(items: list[str] | None) -> list[str]:
    """Keep a language and its stated level as one item."""
    cleaned = [_clean_line(item) for item in items or [] if _clean_line(item)]
    merged: list[str] = []
    index = 0
    while index < len(cleaned):
        current = cleaned[index]
        nxt = cleaned[index + 1] if index + 1 < len(cleaned) else None
        if nxt and _LANGUAGE_RE.match(current) and _LEVEL_RE.match(nxt):
            level = nxt if nxt.lower().startswith("niveau") else f"Niveau {nxt}"
            merged.append(f"{current} ({level})")
            index += 2
            continue
        if _LEVEL_RE.match(current) and merged:
            index += 1
            continue
        merged.append(current)
        index += 1
    return _unique(merged)


def parse_duration(value: str | None) -> tuple[date | None, date | None, str | None]:
    text = _clean_line(value or "")
    if not text:
        return None, None, None
    match = _DURATION_RE.search(text)
    duration = match.group(1) if match else text if _DURATION_RE.search(text) else None
    if duration is None and re.search(r"\b(19|20)\d{2}\b", text):
        duration = text
    if not duration:
        return None, None, None
    depuis = re.search(
        r"depuis\s+(" + "|".join(_MONTHS) + r")\s+(\d{4})",
        duration,
        re.I,
    )
    if depuis:
        start = date(int(depuis.group(2)), _MONTHS[depuis.group(1).lower()], 1)
        return start, None, duration
    ranged = re.search(
        r"(" + "|".join(_MONTHS) + r")\s+(\d{4})\s*(?:à|a|to|-)\s*("
        + "|".join(_MONTHS)
        + r")\s+(\d{4})",
        duration,
        re.I,
    )
    if ranged:
        start = date(int(ranged.group(2)), _MONTHS[ranged.group(1).lower()], 1)
        end = date(int(ranged.group(4)), _MONTHS[ranged.group(3).lower()], 1)
        return start, end, duration
    return None, None, duration


def canonicalize_education_item(item: dict[str, Any]) -> dict[str, Any]:
    degree = (
        item.get("degree")
        or item.get("title")
        or item.get("diploma")
        or item.get("qualification")
    )
    institution = (
        item.get("institution")
        or item.get("school")
        or item.get("university")
        or item.get("établissement")
        or item.get("etablissement")
    )
    duration = item.get("duration") or item.get("dates") or item.get("period")
    start, end, duration_text = parse_duration(str(duration) if duration else None)
    description = item.get("description")
    if duration_text and not description:
        description = duration_text
    field = item.get("field_of_study") or item.get("field")
    return {
        "degree": str(degree).strip() if degree else None,
        "institution": str(institution).strip() if institution else None,
        "field_of_study": str(field).strip() if field else None,
        "duration": duration_text,
        "start_date": start.isoformat() if start else item.get("start_date"),
        "end_date": end.isoformat() if end else item.get("end_date"),
        "description": str(description).strip() if description else None,
    }


def canonicalize_experience_item(item: dict[str, Any]) -> dict[str, Any]:
    title = item.get("job_title") or item.get("title") or item.get("role")
    company = item.get("company") or item.get("employer") or item.get("organization")
    duration = item.get("duration") or item.get("dates") or item.get("period")
    start, end, duration_text = parse_duration(str(duration) if duration else None)
    description = item.get("description")
    if duration_text:
        if description and duration_text not in str(description):
            description = f"{duration_text}. {description}"
        elif not description:
            description = duration_text
    return {
        "job_title": str(title).strip() if title else None,
        "title": str(title).strip() if title else None,
        "company": str(company).strip() if company else None,
        "location": item.get("location"),
        "duration": duration_text,
        "start_date": start.isoformat() if start else item.get("start_date"),
        "end_date": end.isoformat() if end else item.get("end_date"),
        "description": str(description).strip() if description else None,
    }


def _recover_skills(sections: dict[str, list[str]], text: str) -> list[str]:
    skills: list[str] = []
    for line in sections.get("skills", []):
        if "(" in line and ")" in line:
            skills.append(line)
            continue
        parts = [part.strip() for part in re.split(r" {2,}|;", line) if part.strip()]
        if len(parts) == 1 and "," in line:
            parts = [part.strip() for part in line.split(",") if part.strip()]
        skills.extend(parts or [line])
    preamble = " ".join(sections.get("_preamble", []))
    for token in (
        "Intelligence Artificielle",
        "Machine Learning",
        "Data Science",
        "Data engineering",
        "Deep Learning",
    ):
        if token.lower() in preamble.lower() or token.lower() in text.lower():
            skills.append(token)
    tech_line = next(
        (
            line
            for line in sections.get("experience_body", [])
            if line.lower().startswith("technologies")
        ),
        None,
    )
    if tech_line and ":" in tech_line:
        skills.extend(part.strip(" .") for part in tech_line.split(":", 1)[1].split(","))
    return [item for item in _unique(skills) if _appears(text, item)]


def _recover_languages(sections: dict[str, list[str]]) -> list[str]:
    return normalize_languages(sections.get("languages", []))


def _recover_education(lines: list[str], text: str) -> list[dict[str, Any]]:
    start = 0
    end = len(lines)
    for index, line in enumerate(lines):
        if _fold_heading(line) in {"experiences", "expérience", "experience"}:
            end = index
            break
    block = lines[start:end]
    education: list[dict[str, Any]] = []
    pending: list[str] = []
    index = 0
    while index < len(block):
        line = block[index]
        nxt = block[index + 1] if index + 1 < len(block) else ""
        school = None
        duration = None
        if "|" in line:
            left, right = [part.strip() for part in line.split("|", 1)]
            if _SCHOOL_HINT.search(left) or right:
                school = left
                duration = right or (nxt if _DURATION_RE.search(nxt) else None)
                if not right and duration:
                    index += 1
        elif line.endswith("|") and _SCHOOL_HINT.search(line):
            school = line.rstrip("|").strip()
            duration = nxt if _DURATION_RE.search(nxt) else None
            if duration:
                index += 1
        if school and pending:
            degree = " ".join(pending).strip(" ,")
            if _appears(text, school) and _appears(text, degree.split()[0]):
                education.append(
                    canonicalize_education_item(
                        {
                            "degree": degree,
                            "institution": school,
                            "duration": duration,
                        }
                    )
                )
            pending = []
        elif not _DURATION_RE.search(line) and " - " not in line:
            if not re.search(r"@|\+\d|github|linkedin|stage data", line, re.I):
                pending.append(line)
        else:
            pending = []
        index += 1
    return education


def _recover_experience(lines: list[str], text: str) -> list[dict[str, Any]]:
    experience: list[dict[str, Any]] = []
    for index, line in enumerate(lines):
        if " - " not in line or not _DURATION_RE.search(line):
            continue
        company, duration = [part.strip() for part in line.split(" - ", 1)]
        title = lines[index - 1] if index else None
        if not title or _fold_heading(title) in _HEADINGS:
            continue
        if not _appears(text, company) or not _appears(text, title):
            continue
        experience.append(
            canonicalize_experience_item(
                {"title": title, "company": company, "duration": duration}
            )
        )
    return experience


def _recover_projects(sections: dict[str, list[str]], text: str) -> list[dict[str, Any]]:
    body = sections.get("experience_body") or sections.get("projects") or []
    if not body:
        return []
    projects: list[dict[str, Any]] = []
    current_name: str | None = None
    current_lines: list[str] = []

    def flush() -> None:
        nonlocal current_name, current_lines
        if not current_name:
            return
        description = " ".join(current_lines).strip()
        technologies: list[str] = []
        tech_line = next(
            (line for line in current_lines if line.lower().startswith("technologies")),
            None,
        )
        if tech_line and ":" in tech_line:
            technologies = [
                part.strip(" .")
                for part in tech_line.split(":", 1)[1].split(",")
                if part.strip()
            ]
        blob = f"{current_name} {description}".lower()
        for token in (
            "Python",
            "UiPath",
            "Tesseract",
            "FastAPI",
            "Docker",
            "Git",
            "LangChain",
            "ChromaDB",
            "pytest",
            "LLM",
            "RAG",
        ):
            if token.lower() in blob and token not in technologies:
                technologies.append(token)
        if _appears(text, current_name[:40]):
            projects.append(
                {
                    "name": current_name.rstrip(" :"),
                    "description": description or current_name,
                    "technologies": [item for item in technologies if _appears(text, item)],
                }
            )
        current_name = None
        current_lines = []

    for line in body:
        if _PROJECT_START.search(line):
            flush()
            current_name = line
            current_lines = [line]
            continue
        if current_name:
            current_lines.append(line)
    flush()
    return projects


def _recover_identity(lines: list[str], text: str) -> dict[str, str | None]:
    identity: dict[str, str | None] = {
        "full_name": None,
        "email": None,
        "phone": None,
        "location": None,
        "professional_summary": None,
    }
    if lines:
        tokens = lines[0].split()
        if (
            2 <= len(tokens) <= 4
            and not re.search(r"\d", lines[0])
            and all(token[:1].isupper() for token in tokens)
        ):
            identity["full_name"] = lines[0]
    email = _EMAIL_RE.search(text)
    if email:
        identity["email"] = email.group(0)
    phone = _PHONE_RE.search(text)
    if phone:
        identity["phone"] = " ".join(phone.group(0).split())
    for line in lines[:8]:
        if re.search(r"\b(france|montpellier|paris|lyon)\b", line, re.I) and re.search(r"\d", line):
            located = re.search(
                r"\b\d{5}\b.*\b(?:france|montpellier|paris|lyon)\b.*",
                line,
                re.I,
            )
            identity["location"] = _clean_line(located.group(0) if located else line)
            break
    for line in lines:
        if re.search(r"recherche un stage|avec une expertise", line, re.I):
            identity["professional_summary"] = line
            break
    return identity


def _fact(field: str, value: str, evidence: str) -> CvFactEvidence:
    return CvFactEvidence(
        field=field,
        value=value[:2000],
        origin="explicit",
        evidence_text=evidence[:2000],
    )


def complete_cv_extraction(result: CvExtractionResult, source_text: str) -> CvExtractionResult:
    """Fill omitted CV facts from the source text and normalize stored keys."""
    text = source_text or ""
    lines = _lines(text)
    sections = _section_map(lines)
    payload = result.model_dump()

    identity = _recover_identity(lines, text)
    for key, value in identity.items():
        if value and not payload.get(key):
            payload[key] = value

    recovered_skills = _recover_skills(sections, text)
    payload["skills"] = _unique([*(payload.get("skills") or []), *recovered_skills])
    payload["technical_skills"] = _unique(
        [*(payload.get("technical_skills") or []), *recovered_skills]
    )

    education = [
        canonicalize_education_item(item)
        for item in payload.get("education") or []
        if isinstance(item, dict)
    ]
    education = [item for item in education if item.get("degree") or item.get("institution")]
    recovered_education = _recover_education(lines, text)
    if not education:
        education = recovered_education
    elif recovered_education:
        known = {
            str(item.get("institution") or "").lower()
            for item in education
            if item.get("institution")
        }

        def _same_school(left: str, right: str) -> bool:
            if not left or not right:
                return False
            if left in right or right in left:
                return True
            left_tokens = {token for token in re.split(r"[^a-z0-9]+", left) if len(token) > 3}
            right_tokens = {token for token in re.split(r"[^a-z0-9]+", right) if len(token) > 3}
            return bool(left_tokens & right_tokens)

        for item in recovered_education:
            institution = str(item.get("institution") or "").lower()
            if institution and not any(_same_school(institution, existing) for existing in known):
                education.append(item)
                known.add(institution)
            else:
                for current in education:
                    current_school = str(current.get("institution") or "").lower()
                    if _same_school(institution, current_school):
                        if not current.get("duration") and item.get("duration"):
                            current["duration"] = item["duration"]
                            current["start_date"] = current.get("start_date") or item.get(
                                "start_date"
                            )
                            current["end_date"] = current.get("end_date") or item.get("end_date")
                            current["description"] = current.get("description") or item.get(
                                "description"
                            )
    payload["education"] = education

    experience = [
        canonicalize_experience_item(item)
        for item in payload.get("experience") or []
        if isinstance(item, dict)
    ]
    recovered_experience = _recover_experience(lines, text)
    if not experience:
        experience = recovered_experience
    else:
        by_company = {
            str(item.get("company") or "").lower(): item for item in recovered_experience
        }
        for item in experience:
            recovered = by_company.get(str(item.get("company") or "").lower())
            if recovered and not item.get("duration"):
                item["duration"] = recovered.get("duration")
                item["start_date"] = item.get("start_date") or recovered.get("start_date")
                item["end_date"] = item.get("end_date") or recovered.get("end_date")
                if not item.get("description"):
                    item["description"] = recovered.get("description")
    payload["experience"] = experience

    projects = [item for item in payload.get("projects") or [] if isinstance(item, dict)]
    if not projects:
        projects = _recover_projects(sections, text)
    payload["projects"] = projects

    languages = normalize_languages(payload.get("languages") or [])
    if not languages:
        languages = _recover_languages(sections)
    payload["languages"] = languages

    facts = list(payload.get("facts") or [])
    if not facts:
        built: list[CvFactEvidence] = []
        if payload.get("full_name"):
            built.append(_fact("full_name", payload["full_name"], payload["full_name"]))
        for skill in payload["skills"][:12]:
            built.append(_fact("skills", skill, skill))
        for item in education:
            label = " · ".join(
                part for part in (item.get("degree"), item.get("institution")) if part
            )
            if label:
                built.append(_fact("education", label, label))
        for item in projects:
            if item.get("name"):
                built.append(_fact("projects", str(item["name"]), str(item["name"])))
        facts = [item.model_dump() for item in built]
    payload["facts"] = facts
    return CvExtractionResult.model_validate(payload)


def cv_record_is_incomplete(result: CvExtractionResult, source_text: str | None = None) -> bool:
    """True when the CV text states facts that the extraction still lacks."""
    if not source_text:
        education_ok = all(
            (item.get("degree") or item.get("institution"))
            for item in result.education
            if isinstance(item, dict)
        )
        return bool(result.education) and not education_ok
    lines = _lines(source_text)
    sections = _section_map(lines)
    stated_skills = _recover_skills(sections, source_text)
    extracted = {item.lower() for item in result.combined_skills()}
    missing_skills = [item for item in stated_skills if item.lower() not in extracted]
    if stated_skills and len(missing_skills) > 2:
        return True
    if sections.get("skills") and not result.combined_skills():
        return True
    stated_education = _recover_education(lines, source_text)
    if stated_education and len(result.education) < len(stated_education):
        return True
    if result.education and any(
        not (item.get("degree") or item.get("institution"))
        for item in result.education
        if isinstance(item, dict)
    ):
        return True
    stated_projects = _recover_projects(sections, source_text)
    if stated_projects and not result.projects:
        return True
    if sections.get("languages") and not result.languages:
        return True
    return False
