"""Interpret skill phrases without flattening them to a keyword array."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.modules.matching.normalize import (
    EQUIVALENT_GROUPS,
    canonical_skill_name,
    slug_text,
)

_WRAPPER_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"^(?:une?\s+)?(?:bonne\s+|solide\s+)?maitrises?\s+(?:de\s+|du\s+|des\s+|d\s+)?",
        r"^(?:une?\s+)?(?:bonne\s+|solide\s+)?connaissances?\s+(?:de\s+|du\s+|des\s+|d\s+)?",
        r"^(?:experience|experiences)\s+(?:with|in|of|using)\s+",
        r"^(?:experience|experiences)\s+(?:en|de|du|des|avec|dans)\s+",
        r"^(?:strong|solid|good)\s+(?:knowledge|experience|skills?)\s+(?:of|with|in)\s+",
        r"^(?:knowledge|proficiency|mastery|skills?)\s+(?:of|with|in)\s+",
        r"^(?:building|designing|creating|developing)\s+",
        r"^(?:conception|construction|developpement|realisation)\s+(?:de\s+|du\s+|des\s+|d\s+)?",
        r"^(?:applications?|application)\s+",
        r"\s+(?:skills?|skill|experience|connaissances?)$",
    )
)

_SOFT_OR_AMBIGUOUS = (
    "appetence",
    "motiv",
    "passion",
    "curiosite",
    "curiosity",
    "associatif",
    "blog",
    "ticket",
    "restaurant",
    "transport",
    "remboursement",
    "swile",
    "soft skill",
    "esprit d equipe",
    "team spirit",
    "business understanding",
    "customer obsession",
    "grit",
    "nice to have",
    "tasks",
    "evaluation criteria",
    "verification steps",
)

_GENERIC_SKILL_HEADINGS = frozenset(
    {
        "languages",
        "language",
        "programming",
        "skills",
        "competences",
        "competencies",
        "competences techniques",
        "technical skills",
    }
)

PROGRAMMING_LANGUAGES = frozenset(
    {
        "python",
        "java",
        "javascript",
        "typescript",
        "scala",
        "c++",
        "c#",
        "go",
        "ruby",
        "php",
        "kotlin",
        "swift",
        "rust",
    }
)


@dataclass(frozen=True)
class SkillConcept:
    original: str
    folded: str
    core: str
    canonical: str | None
    mentioned_skills: tuple[str, ...]
    ambiguous: bool


def interpret_skill_text(value: str | None) -> SkillConcept:
    original = (value or "").strip()
    folded = slug_text(original)
    core = _strip_wrappers(folded)
    mentioned = _mentioned_skills(folded)
    canonical = _canonical_from_core(core, mentioned)
    return SkillConcept(
        original=original,
        folded=folded,
        core=core or folded,
        canonical=canonical,
        mentioned_skills=mentioned,
        ambiguous=_is_ambiguous(folded, mentioned),
    )


def _strip_wrappers(folded: str) -> str:
    current = folded
    changed = True
    while current and changed:
        changed = False
        for pattern in _WRAPPER_PATTERNS:
            updated = pattern.sub("", current).strip()
            if updated != current:
                current = updated
                changed = True
    return current


def _alias_phrases() -> tuple[tuple[str, str], ...]:
    phrases: list[tuple[str, str]] = []
    for canonical, aliases in EQUIVALENT_GROUPS.items():
        phrases.append((slug_text(canonical), canonical))
        for alias in aliases:
            phrases.append((slug_text(alias), canonical))
    phrases.sort(key=lambda item: len(item[0]), reverse=True)
    return tuple(phrases)


_ALIAS_PHRASES = _alias_phrases()


def _mentioned_skills(folded: str) -> tuple[str, ...]:
    haystack = f" {folded} "
    found: list[str] = []
    occupied = haystack
    for phrase, canonical in _ALIAS_PHRASES:
        if not phrase:
            continue
        needle = f" {phrase} "
        if needle in occupied and canonical not in found:
            found.append(canonical)
            occupied = occupied.replace(needle, " ")
    return tuple(found)


def _canonical_from_core(core: str, mentioned: tuple[str, ...]) -> str | None:
    if not core and not mentioned:
        return None
    if core:
        mapped = canonical_skill_name(core)
        if mapped in EQUIVALENT_GROUPS:
            return mapped
    if len(mentioned) == 1:
        return mentioned[0]
    return None


def _is_ambiguous(folded: str, mentioned: tuple[str, ...]) -> bool:
    if mentioned:
        return False
    if folded in _GENERIC_SKILL_HEADINGS:
        return True
    return any(marker in folded for marker in _SOFT_OR_AMBIGUOUS)
