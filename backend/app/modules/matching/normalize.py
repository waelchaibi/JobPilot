"""Deterministic name normalization and synonym tables for matching.

Related terms are never treated as equivalent; they are classified separately
and explained. Phrase interpretation and multilingual embeddings live in the
semantic matching layer and reuse these tables.
"""

from __future__ import annotations

import re
import unicodedata

_NON_ALNUM = re.compile(r"[^a-z0-9+#]+")

# Canonical form -> aliases. Aliases include the canonical name itself.
EQUIVALENT_GROUPS: dict[str, tuple[str, ...]] = {
    "python": ("python", "py"),
    "javascript": ("javascript", "js", "ecmascript"),
    "typescript": ("typescript", "ts"),
    "postgresql": ("postgresql", "postgres", "pgsql"),
    "kubernetes": ("kubernetes", "k8s"),
    "amazon web services": ("amazon web services", "aws"),
    "google cloud": ("google cloud", "gcp", "google cloud platform"),
    "machine learning": ("machine learning", "ml", "apprentissage automatique"),
    "natural language processing": (
        "natural language processing",
        "nlp",
        "traitement automatique du langage naturel",
        "traitement automatique des langues",
        "taln",
    ),
    "continuous integration": ("continuous integration", "ci"),
    "pytorch": ("pytorch", "torch"),
    "tensorflow": ("tensorflow", "tf"),
    "scikit-learn": ("scikit-learn", "sklearn", "scikit learn"),
    "apache spark": ("apache spark", "spark"),
    "apache airflow": ("apache airflow", "airflow"),
    "node.js": ("node.js", "nodejs", "node"),
    "c++": ("c++", "cpp"),
    "c#": ("c#", "csharp"),
    "retrieval augmented generation": (
        "retrieval augmented generation",
        "retrieval-augmented generation",
        "rag",
        "generation augmentee par recuperation",
        "generation augmentee de recuperation",
    ),
    "rest api": (
        "rest api",
        "rest apis",
        "api rest",
        "apis rest",
        "rest api development",
        "developpement d api rest",
        "developpement d'api rest",
    ),
    "data pipelines": (
        "data pipelines",
        "data pipeline",
        "pipelines de donnees",
        "pipeline de donnees",
    ),
    "deep learning": ("deep learning", "apprentissage profond"),
    "fastapi": ("fastapi",),
    "java": ("java",),
    "sql": ("sql",),
    "docker": ("docker",),
    "hadoop": ("hadoop",),
    "scala": ("scala",),
}

# Undirected related/transferable pairs. These are not treated as equivalent.
RELATED_PAIRS: tuple[tuple[str, str], ...] = (
    ("python", "pandas"),
    ("python", "numpy"),
    ("python", "fastapi"),
    ("python", "django"),
    ("python", "flask"),
    ("python", "python backend development"),
    ("fastapi", "python backend development"),
    ("sql", "postgresql"),
    ("sql", "mysql"),
    ("sql", "dbt"),
    ("javascript", "typescript"),
    ("javascript", "react"),
    ("javascript", "node.js"),
    ("docker", "kubernetes"),
    ("pytorch", "machine learning"),
    ("tensorflow", "machine learning"),
    ("scikit-learn", "machine learning"),
    ("dbt", "analytics engineering"),
)

LANGUAGE_ALIASES: dict[str, str] = {
    "en": "english",
    "eng": "english",
    "anglais": "english",
    "english": "english",
    "fr": "french",
    "fra": "french",
    "francais": "french",
    "français": "french",
    "french": "french",
    "de": "german",
    "german": "german",
    "allemand": "german",
    "es": "spanish",
    "spanish": "spanish",
    "espagnol": "spanish",
    "nl": "dutch",
    "dutch": "dutch",
    "lb": "luxembourgish",
    "luxembourgish": "luxembourgish",
}

COUNTRY_ALIASES: dict[str, str] = {
    "fr": "FR",
    "france": "FR",
    "lu": "LU",
    "luxembourg": "LU",
    "be": "BE",
    "belgium": "BE",
    "de": "DE",
    "germany": "DE",
    "ch": "CH",
    "switzerland": "CH",
}

SENIORITY_RANK: dict[str, int] = {
    "intern": 0,
    "internship": 0,
    "graduate": 1,
    "entry": 1,
    "entry-level": 1,
    "entry level": 1,
    "junior": 1,
    "mid": 2,
    "mid-level": 2,
    "mid level": 2,
    "intermediate": 2,
    "senior": 3,
    "lead": 4,
    "staff": 4,
    "principal": 4,
    "manager": 4,
}

CONTRACT_ALIASES: dict[str, str] = {
    "cdi": "cdi",
    "permanent": "cdi",
    "full-time": "cdi",
    "full time": "cdi",
    "cdd": "cdd",
    "fixed-term": "cdd",
    "fixed term": "cdd",
    "internship": "internship",
    "intern": "internship",
    "stage": "internship",
    "freelance": "freelance",
    "contractor": "freelance",
    "contract": "freelance",
}

WORK_ALIASES: dict[str, str] = {
    "remote": "remote",
    "hybrid": "hybrid",
    "on-site": "on-site",
    "onsite": "on-site",
    "on site": "on-site",
    "office": "on-site",
}


def fold_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(value.strip().lower().split())


def folded_text(value: str | None) -> str:
    return normalize_text(fold_accents(value or ""))


def slug_text(value: str | None) -> str:
    cleaned = folded_text(value).replace("'", "")
    return _NON_ALNUM.sub(" ", cleaned).strip()


def _alias_index(groups: dict[str, tuple[str, ...]]) -> dict[str, str]:
    index: dict[str, str] = {}
    for canonical, aliases in groups.items():
        index[folded_text(canonical)] = canonical
        index[normalize_text(canonical)] = canonical
        for alias in aliases:
            index[folded_text(alias)] = canonical
            index[normalize_text(alias)] = canonical
    return index


_EQUIVALENT_INDEX = _alias_index(EQUIVALENT_GROUPS)


def canonical_skill_name(value: str | None) -> str:
    normalized = normalize_text(value)
    if not normalized:
        return ""
    folded = folded_text(value)
    return _EQUIVALENT_INDEX.get(normalized) or _EQUIVALENT_INDEX.get(folded) or folded


def _related_index() -> dict[str, set[str]]:
    index: dict[str, set[str]] = {}
    for left, right in RELATED_PAIRS:
        left_key = canonical_skill_name(left)
        right_key = canonical_skill_name(right)
        index.setdefault(left_key, set()).add(right_key)
        index.setdefault(right_key, set()).add(left_key)
    return index


_RELATED_INDEX = _related_index()


def skills_equivalent(left: str | None, right: str | None) -> bool:
    left_name = canonical_skill_name(left)
    right_name = canonical_skill_name(right)
    return bool(left_name) and left_name == right_name


def skills_related(left: str | None, right: str | None) -> bool:
    left_name = canonical_skill_name(left)
    right_name = canonical_skill_name(right)
    if not left_name or not right_name or left_name == right_name:
        return False
    return right_name in _RELATED_INDEX.get(left_name, set())


def canonical_language(value: str | None) -> str:
    normalized = normalize_text(value)
    if not normalized:
        return ""
    tokens = normalized.replace(",", " ").split()
    for token in tokens:
        if token in LANGUAGE_ALIASES:
            return LANGUAGE_ALIASES[token]
    return LANGUAGE_ALIASES.get(normalized, normalized)


def canonical_country(value: str | None) -> str | None:
    if not value:
        return None
    normalized = normalize_text(value)
    if normalized in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[normalized]
    if len(value.strip()) == 2:
        return value.strip().upper()
    return value.strip().upper()


def seniority_rank(value: str | None) -> int | None:
    normalized = normalize_text(value)
    if not normalized:
        return None
    return SENIORITY_RANK.get(normalized)


def canonical_contract(value: str | None) -> str | None:
    normalized = normalize_text(value)
    if not normalized:
        return None
    return CONTRACT_ALIASES.get(normalized, normalized)


def canonical_work_arrangement(value: str | None) -> str | None:
    normalized = normalize_text(value)
    if not normalized:
        return None
    return WORK_ALIASES.get(normalized, normalized)


def contains_term(haystack: str | None, needle: str | None) -> bool:
    text = f" {slug_text(haystack)} "
    term = slug_text(needle)
    if not term:
        return False
    return f" {term} " in text
