"""Deterministic scoring engine for matching version 1.0.

A score is a prioritization aid. It is never a probability of interview, hiring,
or success. Unknown job or profile data stays unknown and is not treated as a
negative fact.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.modules.matching.normalize import (
    canonical_contract,
    canonical_country,
    canonical_language,
    canonical_skill_name,
    canonical_work_arrangement,
    contains_term,
    seniority_rank,
    skills_related,
)
from app.modules.matching.weights import DIMENSION_KEYS, normalize_weights

SCORING_VERSION = "1.0"
SCORE_DISCLAIMER = (
    "This score is a prioritization aid for ranking opportunities. "
    "It is not a probability of interview, hiring, or success."
)
RELATED_SKILL_SCORE = 60.0
PREFERRED_REQUIREMENT_WEIGHT = 0.5
INFERRED_REQUIREMENT_WEIGHT = 0.4


@dataclass(frozen=True)
class EvidenceRef:
    entity_type: str
    entity_id: str | None
    label: str
    detail: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "label": self.label,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class CandidateSkillFact:
    id: str
    name: str
    normalized_name: str
    proficiency: str | None = None


@dataclass(frozen=True)
class ExperienceFact:
    id: str
    company: str | None
    job_title: str | None
    description: str | None


@dataclass(frozen=True)
class EducationFact:
    id: str
    institution: str | None
    degree: str | None
    field_of_study: str | None
    description: str | None


@dataclass(frozen=True)
class ProjectFact:
    id: str
    name: str | None
    description: str | None
    technologies: tuple[str, ...]
    outcomes: str | None


@dataclass(frozen=True)
class EvidenceFact:
    id: str
    skill_id: str | None
    evidence_type: str
    title: str
    description: str | None
    verified_by_candidate: bool


@dataclass(frozen=True)
class PreferenceFact:
    target_roles: tuple[str, ...] = ()
    target_countries: tuple[str, ...] = ()
    contract_types: tuple[str, ...] = ()
    work_arrangements: tuple[str, ...] = ()
    seniority_levels: tuple[str, ...] = ()
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str | None = None
    languages: tuple[str, ...] = ()


@dataclass(frozen=True)
class CandidateSnapshot:
    id: str
    location: str | None
    skills: tuple[CandidateSkillFact, ...]
    experience: tuple[ExperienceFact, ...]
    education: tuple[EducationFact, ...]
    projects: tuple[ProjectFact, ...]
    evidence: tuple[EvidenceFact, ...]
    preferences: PreferenceFact


@dataclass(frozen=True)
class RequirementFact:
    name: str
    normalized_name: str
    requirement_type: str
    category: str
    importance: str | None = None
    evidence_text: str | None = None


@dataclass(frozen=True)
class JobSnapshot:
    id: str
    title: str | None
    country: str | None
    location_text: str | None
    work_arrangement: str | None
    contract_type: str | None
    seniority: str | None
    salary_min: int | None
    salary_max: int | None
    salary_currency: str | None
    salary_period: str | None
    language_requirements: tuple[str, ...]
    requirements: tuple[RequirementFact, ...]
    description_hash: str
    extraction_run_id: str | None = None


@dataclass
class DimensionResult:
    score: float | None
    strengths: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)
    concerns: list[str] = field(default_factory=list)
    evidence_refs: list[EvidenceRef] = field(default_factory=list)


@dataclass(frozen=True)
class MatchResult:
    overall_score: float | None
    coverage: float
    score_breakdown: dict[str, float | None]
    strengths: list[str]
    gaps: list[str]
    unknowns: list[str]
    concerns: list[str]
    evidence_refs: list[dict[str, Any]]
    recommendation: str
    scoring_version: str
    weights: dict[str, float]
    missing_required_skills: list[str] = field(default_factory=list)
    missing_preferred_skills: list[str] = field(default_factory=list)
    score_disclaimer: str = SCORE_DISCLAIMER
    score_is_hiring_probability: bool = False

    def as_output(self) -> dict[str, Any]:
        return {
            "overall_score": self.overall_score,
            "coverage": self.coverage,
            "score_breakdown": self.score_breakdown,
            "strengths": self.strengths,
            "gaps": self.gaps,
            "unknowns": self.unknowns,
            "concerns": self.concerns,
            "evidence_refs": self.evidence_refs,
            "recommendation": self.recommendation,
            "scoring_version": self.scoring_version,
            "weights": self.weights,
            "missing_required_skills": self.missing_required_skills,
            "missing_preferred_skills": self.missing_preferred_skills,
            "score_disclaimer": self.score_disclaimer,
            "score_is_hiring_probability": self.score_is_hiring_probability,
        }


def _round_score(value: float) -> float:
    return round(value, 1)


def _requirement_weight(requirement_type: str) -> float:
    if requirement_type == "preferred":
        return PREFERRED_REQUIREMENT_WEIGHT
    if requirement_type == "inferred":
        return INFERRED_REQUIREMENT_WEIGHT
    if requirement_type == "unknown":
        return 0.0
    return 1.0


def _skill_index(candidate: CandidateSnapshot) -> dict[str, list[EvidenceRef]]:
    index: dict[str, list[EvidenceRef]] = {}

    def add(name: str, ref: EvidenceRef) -> None:
        key = canonical_skill_name(name)
        if key:
            index.setdefault(key, []).append(ref)

    for skill in candidate.skills:
        add(
            skill.normalized_name or skill.name,
            EvidenceRef(
                "skill",
                skill.id,
                skill.name,
                "Candidate-listed skill; proficiency is self-assessed when present.",
            ),
        )
    for project in candidate.projects:
        for technology in project.technologies:
            add(
                technology,
                EvidenceRef(
                    "project",
                    project.id,
                    project.name or "Project",
                    f"Candidate-listed project technology: {technology}.",
                ),
            )
    for item in candidate.evidence:
        add(
            item.title,
            EvidenceRef(
                "evidence",
                item.id,
                item.title,
                "Candidate evidence title.",
            ),
        )
        if item.description:
            for skill in candidate.skills:
                if contains_term(item.description, skill.name):
                    add(
                        skill.name,
                        EvidenceRef("evidence", item.id, item.title, item.description),
                    )
    return index


def _related_evidence(
    required_name: str, index: dict[str, list[EvidenceRef]]
) -> tuple[str, list[EvidenceRef]] | None:
    required_key = canonical_skill_name(required_name)
    for candidate_key, refs in index.items():
        if skills_related(required_key, candidate_key):
            return candidate_key, refs
    return None


def _text_corpus(candidate: CandidateSnapshot) -> list[tuple[str, EvidenceRef, str]]:
    corpus: list[tuple[str, EvidenceRef, str]] = []
    for item in candidate.experience:
        text = " ".join(part for part in (item.job_title, item.company, item.description) if part)
        if text:
            corpus.append(
                (
                    text,
                    EvidenceRef(
                        "experience",
                        item.id,
                        item.job_title or item.company or "Experience",
                    ),
                    text,
                )
            )
    for item in candidate.education:
        text = " ".join(
            part
            for part in (
                item.degree,
                item.field_of_study,
                item.institution,
                item.description,
            )
            if part
        )
        if text:
            corpus.append(
                (
                    text,
                    EvidenceRef(
                        "education",
                        item.id,
                        item.degree or item.field_of_study or item.institution or "Education",
                    ),
                    text,
                )
            )
    for item in candidate.projects:
        text = " ".join(
            part
            for part in (item.name, item.description, " ".join(item.technologies), item.outcomes)
            if part
        )
        if text:
            corpus.append((text, EvidenceRef("project", item.id, item.name or "Project"), text))
    for item in candidate.evidence:
        text = " ".join(part for part in (item.title, item.description) if part)
        if text:
            corpus.append((text, EvidenceRef("evidence", item.id, item.title), text))
    return corpus


def _has_candidate_background(candidate: CandidateSnapshot) -> bool:
    return bool(
        candidate.experience or candidate.education or candidate.projects or candidate.evidence
    )


def score_technical_skills(candidate: CandidateSnapshot, job: JobSnapshot) -> DimensionResult:
    technical = [item for item in job.requirements if item.category == "technical"]
    result = DimensionResult(score=None)
    if not technical:
        result.unknowns.append("No technical requirements were extracted for this job.")
        return result

    index = _skill_index(candidate)
    if not index:
        result.unknowns.append(
            "No candidate skills or project technologies are recorded, so technical fit is unknown."
        )
        return result

    weighted_score = 0.0
    classified_weight = 0.0
    for requirement in technical:
        label = requirement.name
        kind = requirement.requirement_type
        prefix = "Inferred requirement" if kind == "inferred" else kind.capitalize()
        weight = _requirement_weight(kind)
        if weight == 0:
            result.unknowns.append(
                f"Technical item {label} has unknown requirement type and is not scored."
            )
            continue
        exact_key = canonical_skill_name(requirement.normalized_name or requirement.name)
        if exact_key in index:
            refs = index[exact_key]
            raw_required = (requirement.normalized_name or requirement.name).strip().lower()
            raw_listed = {
                (skill.normalized_name or skill.name).strip().lower() for skill in candidate.skills
            }
            match_kind = "exact" if raw_required in raw_listed else "equivalent"
            classified_weight += weight
            weighted_score += 100.0 * weight
            article = "an" if match_kind == "exact" else "an"
            result.strengths.append(f"{prefix} skill {label} is {article} {match_kind} match.")
            result.evidence_refs.extend(refs)
            continue

        related = _related_evidence(requirement.normalized_name or requirement.name, index)
        if related is not None:
            related_name, refs = related
            classified_weight += weight
            weighted_score += RELATED_SKILL_SCORE * weight
            result.strengths.append(
                f"{prefix} skill {label} is related to candidate skill {related_name}, "
                "which is not treated as equivalent."
            )
            result.evidence_refs.extend(refs)
            continue

        result.unknowns.append(
            f"{prefix} skill {label} is unverified on the candidate profile; "
            "absence is not treated as a confirmed gap."
        )
        # Missing skills stay unverified rather than confirmed gaps. They are listed
        # separately so required and optional items are not mixed.

    if classified_weight == 0:
        result.score = None
        return result
    result.score = _round_score(weighted_score / classified_weight)
    return result


def score_experience(candidate: CandidateSnapshot, job: JobSnapshot) -> DimensionResult:
    relevant = [item for item in job.requirements if item.category in {"experience", "education"}]
    result = DimensionResult(score=None)
    if not relevant:
        result.unknowns.append("The job does not state experience or education requirements.")
        return result
    if not _has_candidate_background(candidate):
        result.unknowns.append(
            "No candidate experience, education, projects or evidence are recorded, "
            "so alignment is unknown."
        )
        return result

    corpus = _text_corpus(candidate)
    weighted_score = 0.0
    classified_weight = 0.0
    for requirement in relevant:
        weight = _requirement_weight(requirement.requirement_type)
        kind = requirement.requirement_type
        prefix = "Inferred requirement" if kind == "inferred" else kind.capitalize()
        matches = [
            ref
            for text, ref, _ in corpus
            if contains_term(text, requirement.name)
            or contains_term(text, requirement.normalized_name)
        ]
        if matches:
            classified_weight += weight
            weighted_score += 100.0 * weight
            result.strengths.append(
                f"{prefix} {requirement.category} item '{requirement.name}' "
                "is supported by candidate records."
            )
            result.evidence_refs.extend(matches)
        else:
            result.unknowns.append(
                f"{prefix} {requirement.category} item '{requirement.name}' is unverified; "
                "missing profile text is not treated as a confirmed gap."
            )
    if classified_weight == 0:
        return result
    result.score = _round_score(weighted_score / classified_weight)
    return result


def score_seniority(candidate: CandidateSnapshot, job: JobSnapshot) -> DimensionResult:
    result = DimensionResult(score=None)
    job_rank = seniority_rank(job.seniority)
    if job.seniority is None or job_rank is None:
        result.unknowns.append("Job seniority is unknown.")
        return result
    preferred = [
        level
        for level in candidate.preferences.seniority_levels
        if seniority_rank(level) is not None
    ]
    if not preferred:
        result.unknowns.append("Candidate seniority preferences are unknown.")
        return result

    preferred_ranks = [
        rank for rank in (seniority_rank(level) for level in preferred) if rank is not None
    ]
    distance = min(abs(job_rank - rank) for rank in preferred_ranks)
    if distance == 0:
        result.score = 100.0
        result.strengths.append(f"Job seniority '{job.seniority}' matches a preferred seniority.")
    elif distance == 1:
        result.score = 60.0
        result.concerns.append(
            f"Job seniority '{job.seniority}' is adjacent to the preferred seniority levels."
        )
    else:
        result.score = 20.0
        result.concerns.append(
            f"Job seniority '{job.seniority}' is outside the preferred seniority levels."
        )
    result.evidence_refs.append(
        EvidenceRef("preference", None, "seniority_levels", ", ".join(preferred))
    )
    return result


def score_location_contract(candidate: CandidateSnapshot, job: JobSnapshot) -> DimensionResult:
    result = DimensionResult(score=None)
    parts: list[float] = []
    prefs = candidate.preferences

    job_country = canonical_country(job.country)
    preferred_countries = [canonical_country(item) for item in prefs.target_countries if item]
    preferred_countries = [item for item in preferred_countries if item]
    if job_country and preferred_countries:
        if job_country in preferred_countries:
            parts.append(100.0)
            result.strengths.append(f"Job country {job_country} matches a target country.")
        else:
            parts.append(0.0)
            result.concerns.append(
                f"Job country {job_country} is outside the configured target countries."
            )
        result.evidence_refs.append(
            EvidenceRef("preference", None, "target_countries", ", ".join(prefs.target_countries))
        )
    elif job_country or preferred_countries:
        result.unknowns.append("Country alignment is incomplete because one side is unknown.")

    if job.location_text and candidate.location:
        if contains_term(job.location_text, candidate.location) or contains_term(
            candidate.location, job.location_text
        ):
            parts.append(100.0)
            result.strengths.append("Job location matches the candidate location.")
        else:
            parts.append(50.0)
            result.unknowns.append(
                "Job location and candidate location differ; "
                "this is not treated as a hard mismatch."
            )
        result.evidence_refs.append(
            EvidenceRef("profile", candidate.id, "location", candidate.location)
        )
    elif job.location_text or candidate.location:
        result.unknowns.append("Location alignment is incomplete because one side is unknown.")

    job_contract = canonical_contract(job.contract_type)
    preferred_contracts = [canonical_contract(item) for item in prefs.contract_types if item]
    preferred_contracts = [item for item in preferred_contracts if item]
    if job_contract and preferred_contracts:
        if job_contract in preferred_contracts:
            parts.append(100.0)
            result.strengths.append(f"Contract type '{job.contract_type}' matches a preference.")
        else:
            parts.append(0.0)
            result.concerns.append(
                f"Contract type '{job.contract_type}' is outside the configured preferences."
            )
        result.evidence_refs.append(
            EvidenceRef("preference", None, "contract_types", ", ".join(prefs.contract_types))
        )
    elif job_contract or preferred_contracts:
        result.unknowns.append("Contract alignment is incomplete because one side is unknown.")

    job_work = canonical_work_arrangement(job.work_arrangement)
    preferred_work = [canonical_work_arrangement(item) for item in prefs.work_arrangements if item]
    preferred_work = [item for item in preferred_work if item]
    if job_work and preferred_work:
        if job_work in preferred_work:
            parts.append(100.0)
            result.strengths.append(
                f"Work arrangement '{job.work_arrangement}' matches a preference."
            )
        else:
            parts.append(20.0)
            result.concerns.append(
                f"Work arrangement '{job.work_arrangement}' is outside the configured preferences."
            )
        result.evidence_refs.append(
            EvidenceRef("preference", None, "work_arrangements", ", ".join(prefs.work_arrangements))
        )
    elif job_work or preferred_work:
        result.unknowns.append(
            "Work-arrangement alignment is incomplete because one side is unknown."
        )

    if not parts:
        if not result.unknowns:
            result.unknowns.append("Location and contract details are unknown.")
        return result
    result.score = _round_score(sum(parts) / len(parts))
    return result


def _job_languages(job: JobSnapshot) -> list[tuple[str, str | None, str]]:
    languages: list[tuple[str, str | None, str]] = []
    seen: set[str] = set()
    for item in job.language_requirements:
        canonical = canonical_language(item)
        if canonical and canonical not in seen:
            languages.append((canonical, None, item))
            seen.add(canonical)
    for requirement in job.requirements:
        if requirement.category != "language":
            continue
        canonical = canonical_language(requirement.normalized_name or requirement.name)
        if canonical and canonical not in seen:
            languages.append((canonical, requirement.importance, requirement.name))
            seen.add(canonical)
    return languages


def score_languages(candidate: CandidateSnapshot, job: JobSnapshot) -> DimensionResult:
    result = DimensionResult(score=None)
    job_languages = _job_languages(job)
    if not job_languages:
        result.unknowns.append("Job language requirements are unknown.")
        return result
    candidate_languages = [
        canonical_language(item)
        for item in candidate.preferences.languages
        if canonical_language(item)
    ]
    if not candidate_languages:
        result.unknowns.append(
            "Candidate languages are unknown; missing language data is not treated "
            "as a lack of languages."
        )
        return result

    matched = 0
    for canonical, importance, label in job_languages:
        if canonical in candidate_languages:
            matched += 1
            result.strengths.append(f"Language {label} is listed on the candidate profile.")
            if importance:
                result.unknowns.append(
                    f"Language level for {label} is not fully verified against '{importance}'."
                )
        else:
            result.unknowns.append(
                f"Language {label} is not listed on the profile; "
                "absence is unverified, not a confirmed gap."
            )
    result.evidence_refs.append(
        EvidenceRef("preference", None, "languages", ", ".join(candidate.preferences.languages))
    )
    if matched == 0:
        result.score = None
        return result
    result.score = _round_score(100.0 * matched / len(job_languages))
    return result


def _salary_bounds(minimum: int | None, maximum: int | None) -> tuple[int | None, int | None]:
    if minimum is None and maximum is None:
        return None, None
    return minimum if minimum is not None else maximum, maximum if maximum is not None else minimum


def score_salary(candidate: CandidateSnapshot, job: JobSnapshot) -> DimensionResult:
    result = DimensionResult(score=None)
    job_min, job_max = _salary_bounds(job.salary_min, job.salary_max)
    pref_min, pref_max = _salary_bounds(
        candidate.preferences.salary_min, candidate.preferences.salary_max
    )
    if job_min is None or job_max is None:
        result.unknowns.append("Job salary is unknown.")
        return result
    if pref_min is None or pref_max is None:
        result.unknowns.append("Candidate salary preferences are unknown.")
        return result
    job_currency = (job.salary_currency or "").upper() or None
    pref_currency = (candidate.preferences.salary_currency or "").upper() or None
    if job_currency and pref_currency and job_currency != pref_currency:
        result.unknowns.append(
            "Salary currencies differ, so salary alignment is unknown rather than converted."
        )
        return result

    overlaps = job_max >= pref_min and job_min <= pref_max
    if overlaps:
        result.score = 100.0
        result.strengths.append("Listed salary overlaps the candidate's preferred range.")
    elif job_max < pref_min:
        result.score = 20.0
        result.concerns.append("Listed salary is below the candidate's preferred minimum.")
    else:
        result.score = 80.0
        result.strengths.append("Listed salary is above the candidate's preferred range.")
    result.evidence_refs.append(
        EvidenceRef(
            "preference",
            None,
            "salary",
            f"{candidate.preferences.salary_min}-{candidate.preferences.salary_max}",
        )
    )
    return result


def _recommendation(overall: float | None, coverage: float) -> str:
    if overall is None or coverage < 40:
        return "consider"
    if overall >= 75 and coverage >= 50:
        return "prioritize"
    if overall >= 50:
        return "consider"
    return "low_priority"


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            ordered.append(item)
    return ordered


def _unique_refs(items: list[EvidenceRef]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str | None, str]] = set()
    ordered: list[dict[str, Any]] = []
    for item in items:
        key = (item.entity_type, item.entity_id, item.label)
        if key in seen:
            continue
        seen.add(key)
        ordered.append(item.as_dict())
    return ordered


def score_match(
    candidate: CandidateSnapshot,
    job: JobSnapshot,
    weights: dict[str, Any] | None = None,
) -> MatchResult:
    normalized_weights = normalize_weights(weights)
    dimensions = {
        "technical_skills": score_technical_skills(candidate, job),
        "experience_alignment": score_experience(candidate, job),
        "seniority_alignment": score_seniority(candidate, job),
        "location_contract": score_location_contract(candidate, job),
        "languages": score_languages(candidate, job),
        "salary": score_salary(candidate, job),
    }
    breakdown = {key: dimensions[key].score for key in DIMENSION_KEYS}
    applicable = [
        (key, dimensions[key].score, normalized_weights[key])
        for key in DIMENSION_KEYS
        if dimensions[key].score is not None
    ]
    applicable_weight = sum(weight for _, _, weight in applicable)
    total_weight = sum(normalized_weights.values())
    coverage = _round_score(100.0 * applicable_weight / total_weight) if total_weight else 0.0
    if not applicable or applicable_weight <= 0:
        overall = None
    else:
        overall = _round_score(
            sum(score * weight for _, score, weight in applicable) / applicable_weight
        )

    strengths: list[str] = []
    gaps: list[str] = []
    unknowns: list[str] = []
    concerns: list[str] = []
    refs: list[EvidenceRef] = []
    for key in DIMENSION_KEYS:
        strengths.extend(dimensions[key].strengths)
        gaps.extend(dimensions[key].gaps)
        unknowns.extend(dimensions[key].unknowns)
        concerns.extend(dimensions[key].concerns)
        refs.extend(dimensions[key].evidence_refs)

    missing_required, missing_preferred = _missing_skills(candidate, job)

    return MatchResult(
        overall_score=overall,
        coverage=coverage,
        score_breakdown=breakdown,
        strengths=_unique(strengths),
        gaps=_unique(gaps),
        unknowns=_unique(unknowns),
        concerns=_unique(concerns),
        evidence_refs=_unique_refs(refs),
        recommendation=_recommendation(overall, coverage),
        scoring_version=SCORING_VERSION,
        weights=normalized_weights,
        missing_required_skills=missing_required,
        missing_preferred_skills=missing_preferred,
    )


def _missing_skills(
    candidate: CandidateSnapshot, job: JobSnapshot
) -> tuple[list[str], list[str]]:
    index = _skill_index(candidate)
    required: list[str] = []
    preferred: list[str] = []
    for requirement in job.requirements:
        if requirement.category != "technical":
            continue
        key = canonical_skill_name(requirement.normalized_name or requirement.name)
        related = _related_evidence(requirement.normalized_name or requirement.name, index)
        if key in index or related:
            continue
        if requirement.requirement_type == "preferred":
            preferred.append(requirement.name)
        elif requirement.requirement_type in {"required", "explicit"}:
            required.append(requirement.name)
    return _unique(required), _unique(preferred)
