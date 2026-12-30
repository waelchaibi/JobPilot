"""Classify how a job requirement relates to candidate evidence."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.modules.matching.concepts import (
    PROGRAMMING_LANGUAGES,
    SkillConcept,
    interpret_skill_text,
)
from app.modules.matching.embeddings import (
    cosine_similarity,
    embedding_model_id,
    embeddings_available,
)
from app.modules.matching.normalize import canonical_skill_name, folded_text, skills_related

RELATIONSHIPS = (
    "equivalent",
    "strongly_related",
    "partially_related",
    "unrelated",
    "uncertain",
)
RELATIONSHIP_RANK = {
    "equivalent": 5,
    "strongly_related": 4,
    "partially_related": 3,
    "uncertain": 2,
    "unrelated": 1,
}
EQUIVALENT_SIMILARITY = 0.82
PARTIAL_SIMILARITY = 0.55
UNRELATED_SIMILARITY = 0.40
# Pairs that must never be treated as related or equivalent through embeddings alone.
EXPLICITLY_UNRELATED: frozenset[tuple[str, str]] = frozenset(
    {
        ("amazon web services", "java"),
        ("aws", "java"),
        ("pytorch", "pyspark"),
        ("pyspark", "pytorch"),
        ("tensorflow", "pyspark"),
        ("mlops", "java"),
    }
)
FULL_MATCH_SCORE = 100.0
STRONGLY_RELATED_SCORE = 60.0
PARTIALLY_RELATED_SCORE = 40.0


@dataclass(frozen=True)
class EvidenceCandidate:
    original: str
    entity_type: str
    entity_id: str | None
    label: str
    detail: str | None
    evidence_strength: str
    verification_status: str
    source_section: str
    context_text: str


@dataclass(frozen=True)
class RequirementMatch:
    original_wording: str
    canonical_skill: str | None
    requirement_type: str
    source_section: str
    context: str | None
    relationship: str
    confidence: float
    comparison_method: str
    candidate_skill: str | None
    supporting_evidence: dict[str, Any] | None
    evidence_strength: str
    verification_status: str
    semantic_similarity: float | None
    embedding_model: str | None
    full_skill_match: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "original_wording": self.original_wording,
            "canonical_skill": self.canonical_skill,
            "requirement_type": self.requirement_type,
            "source_section": self.source_section,
            "context": self.context,
            "relationship": self.relationship,
            "confidence": self.confidence,
            "comparison_method": self.comparison_method,
            "candidate_skill": self.candidate_skill,
            "supporting_evidence": self.supporting_evidence,
            "evidence_strength": self.evidence_strength,
            "verification_status": self.verification_status,
            "semantic_similarity": self.semantic_similarity,
            "embedding_model": self.embedding_model,
            "full_skill_match": self.full_skill_match,
        }


def classify_pair(left: str, right: str) -> tuple[str, str, float, float | None]:
    """Return relationship, method, confidence, and similarity for two expressions."""
    left_concept = interpret_skill_text(left)
    right_concept = interpret_skill_text(right)
    return _classify_concepts(left_concept, right_concept)


def _multi_skill_phrase(concept: SkillConcept) -> bool:
    if len(concept.mentioned_skills) > 1:
        return True
    lowered = (concept.original or "").lower()
    return any(token in lowered for token in (" and ", " et ", " & ", ", "))


def _full_skill_equivalence(requirement: SkillConcept, relationship: str) -> bool:
    if relationship != "equivalent":
        return False
    if _multi_skill_phrase(requirement):
        return False
    if _long_requirement_phrase(requirement):
        return False
    return True


def _experience_title_evidence(evidence: EvidenceCandidate) -> bool:
    if evidence.entity_type not in {"experience", "evidence"}:
        return False
    return _job_title_like(interpret_skill_text(evidence.original or evidence.label))


def match_requirement(
    *,
    original_wording: str,
    normalized_name: str | None,
    requirement_type: str,
    source_section: str,
    context: str | None,
    extraction_confidence: float | None,
    evidence: list[EvidenceCandidate],
) -> RequirementMatch:
    requirement = interpret_skill_text(original_wording or normalized_name)
    best: RequirementMatch | None = None
    for item in evidence:
        relationship, method, confidence, similarity = _classify_against_evidence(
            requirement, item
        )
        candidate = RequirementMatch(
            original_wording=original_wording,
            canonical_skill=requirement.canonical,
            requirement_type=requirement_type,
            source_section=source_section,
            context=context,
            relationship=relationship,
            confidence=_combine_confidence(confidence, extraction_confidence),
            comparison_method=method,
            candidate_skill=item.original if relationship != "unrelated" else None,
            supporting_evidence=(
                {
                    "entity_type": item.entity_type,
                    "entity_id": item.entity_id,
                    "label": item.label,
                    "detail": item.detail,
                    "source_section": item.source_section,
                    "description": item.context_text,
                }
                if relationship in {"equivalent", "strongly_related", "partially_related"}
                else None
            ),
            evidence_strength=(
                item.evidence_strength
                if relationship in {"equivalent", "strongly_related", "partially_related"}
                else "none"
            ),
            verification_status=(
                item.verification_status
                if relationship in {"equivalent", "strongly_related", "partially_related"}
                else "unverified"
            ),
            semantic_similarity=similarity,
            embedding_model=embedding_model_id() if similarity is not None else None,
            full_skill_match=_full_skill_equivalence(requirement, relationship),
        )
        if best is None or _is_better(candidate, best):
            best = candidate
    if best is not None and best.relationship != "unrelated":
        return best
    fallback_relationship = "uncertain" if requirement.ambiguous or not evidence else "unrelated"
    if requirement.ambiguous:
        fallback_relationship = "uncertain"
    return RequirementMatch(
        original_wording=original_wording,
        canonical_skill=requirement.canonical,
        requirement_type=requirement_type,
        source_section=source_section,
        context=context,
        relationship=fallback_relationship,
        confidence=_combine_confidence(
            0.4 if fallback_relationship == "uncertain" else 0.7,
            extraction_confidence,
        ),
        comparison_method="none",
        candidate_skill=None,
        supporting_evidence=None,
        evidence_strength="none",
        verification_status="unverified",
        semantic_similarity=best.semantic_similarity if best is not None else None,
        embedding_model=(
            embedding_model_id() if best and best.semantic_similarity is not None else None
        ),
        full_skill_match=False,
    )


def _title_only_job_record(evidence: EvidenceCandidate) -> bool:
    if evidence.entity_type not in {"experience", "evidence"}:
        return False
    if (evidence.detail or "").strip():
        return False
    title = (evidence.original or "").strip()
    return bool(title) and len(title.split()) <= 8


def _long_requirement_phrase(requirement: SkillConcept) -> bool:
    return len((requirement.original or "").split()) >= 8


def _cap_title_only_match(
    relationship: str, requirement: SkillConcept, evidence: EvidenceCandidate
) -> str:
    if relationship not in {"equivalent", "strongly_related"}:
        return relationship
    if not _title_only_job_record(evidence):
        return relationship
    if _long_requirement_phrase(requirement):
        return "partially_related"
    if requirement.canonical is None and len(requirement.mentioned_skills) == 0:
        return "uncertain"
    return relationship


def _classify_against_evidence(
    requirement: SkillConcept, evidence: EvidenceCandidate
) -> tuple[str, str, float, float | None]:
    if _title_only_job_record(evidence) and evidence.entity_type == "experience":
        evidence_concept = interpret_skill_text(evidence.original)
        relationship, method, confidence, similarity = _classify_concepts(
            requirement, evidence_concept
        )
        relationship = _cap_title_only_match(relationship, requirement, evidence)
        return relationship, method, confidence, similarity
    title_evidence = _experience_title_evidence(evidence)
    if title_evidence:
        if not evidence.context_text or evidence.context_text.strip() == (
            evidence.original or ""
        ).strip():
            return "unrelated", "title_not_skill_evidence", 0.9, None
        evidence_concept = interpret_skill_text(evidence.context_text)
        relationship, method, confidence, similarity = _classify_concepts(
            requirement, evidence_concept
        )
        relationship = _cap_title_only_match(relationship, requirement, evidence)
        if relationship in {"equivalent", "strongly_related"}:
            if not _requirement_supported_by_text(requirement, evidence.context_text):
                relationship = (
                    "partially_related"
                    if relationship == "equivalent"
                    else "uncertain"
                )
            elif requirement.canonical and requirement.canonical not in (
                evidence.context_text.lower()
            ):
                relationship = "partially_related"
        return relationship, method, confidence, similarity
    evidence_concept = interpret_skill_text(evidence.original)
    relationship, method, confidence, similarity = _classify_concepts(
        requirement, evidence_concept
    )
    relationship = _cap_title_only_match(relationship, requirement, evidence)
    if relationship == "equivalent":
        return relationship, method, confidence, similarity
    if evidence.context_text and evidence.context_text != evidence.original:
        context_concept = interpret_skill_text(evidence.context_text)
        ctx_relationship, ctx_method, ctx_confidence, ctx_similarity = _classify_concepts(
            requirement, context_concept
        )
        ctx_relationship = _cap_title_only_match(ctx_relationship, requirement, evidence)
        if RELATIONSHIP_RANK[ctx_relationship] > RELATIONSHIP_RANK[relationship]:
            method = f"contextual_{ctx_method}"
            return ctx_relationship, method, min(ctx_confidence, 0.86), ctx_similarity
        if not _title_only_job_record(evidence):
            token_hit = _requirement_supported_by_text(requirement, evidence.context_text)
            if token_hit and relationship in {"unrelated", "uncertain"}:
                return "equivalent", "contextual_mention", 0.84, similarity
    return relationship, method, confidence, similarity


def _classify_concepts(
    left: SkillConcept, right: SkillConcept
) -> tuple[str, str, float, float | None]:
    if not left.folded or not right.folded:
        return "uncertain", "none", 0.3, None

    if left.folded == right.folded or folded_text(left.original) == folded_text(right.original):
        return "equivalent", "exact", 1.0, 1.0

    if _explicitly_unrelated_pair(left, right):
        similarity = _best_similarity(left, right)
        return "unrelated", "unrelated_table", 0.92, similarity

    if len(left.mentioned_skills) > 1 and right.canonical in left.mentioned_skills:
        return "partially_related", "partial_overlap", 0.72, 1.0
    if len(right.mentioned_skills) > 1 and left.canonical in right.mentioned_skills:
        return "partially_related", "partial_overlap", 0.72, 1.0

    if left.canonical and right.canonical and left.canonical == right.canonical:
        if _blocked_equivalent(left, right):
            similarity = _best_similarity(left, right)
            if similarity is not None and similarity >= PARTIAL_SIMILARITY:
                return "partially_related", "semantic", round(similarity, 3), round(similarity, 3)
            return "uncertain", "blocked_phrase", 0.45, similarity
        if _multi_skill_phrase(left) or (
            _long_requirement_phrase(left) and not _long_requirement_phrase(right)
        ):
            return "partially_related", "partial_overlap", 0.72, None
        method = "alias" if left.folded != right.folded else "exact"
        return "equivalent", method, 0.96, None

    if _language_conflict(left, right):
        similarity = _best_similarity(left, right)
        return "unrelated", "language_conflict", 0.9, similarity

    if (left.ambiguous or right.ambiguous) and not (
        left.canonical and right.canonical and left.canonical == right.canonical
    ):
        similarity = _best_similarity(left, right)
        return "uncertain", "ambiguous", 0.42, similarity

    if _related_concepts(left, right):
        similarity = _best_similarity(left, right)
        return "strongly_related", "related_table", 0.8, similarity

    if _partial_bundle(left, right):
        similarity = _best_similarity(left, right)
        return "partially_related", "partial_overlap", 0.72, similarity

    similarity = _best_similarity(left, right)
    if similarity is None:
        if left.ambiguous or right.ambiguous:
            return "uncertain", "ambiguous", 0.35, None
        return "uncertain", "no_embedding", 0.3, None

    if similarity >= EQUIVALENT_SIMILARITY and not _blocked_equivalent(left, right):
        return "equivalent", "semantic", round(similarity, 3), round(similarity, 3)
    if similarity >= PARTIAL_SIMILARITY:
        relation = "strongly_related" if similarity >= 0.70 else "partially_related"
        return relation, "semantic", round(similarity, 3), round(similarity, 3)
    if left.ambiguous or right.ambiguous:
        return "uncertain", "ambiguous", 0.4, round(similarity, 3)
    if similarity < UNRELATED_SIMILARITY:
        return "unrelated", "semantic", round(1.0 - similarity, 3), round(similarity, 3)
    return "uncertain", "semantic", 0.45, round(similarity, 3)


def _best_similarity(left: SkillConcept, right: SkillConcept) -> float | None:
    if not embeddings_available():
        return None
    scores: list[float] = []
    for left_text in {left.original, left.core, left.folded}:
        for right_text in {right.original, right.core, right.folded}:
            if not left_text or not right_text:
                continue
            value = cosine_similarity(left_text, right_text)
            if value is not None:
                scores.append(value)
    return max(scores) if scores else None


def _related_concepts(left: SkillConcept, right: SkillConcept) -> bool:
    left_keys = {left.canonical, *left.mentioned_skills, canonical_skill_name(left.core)}
    right_keys = {right.canonical, *right.mentioned_skills, canonical_skill_name(right.core)}
    if "python backend development" in {left.core, right.core, left.folded, right.folded}:
        left_keys.add("python backend development")
        right_keys.add("python backend development")
    for left_key in left_keys:
        for right_key in right_keys:
            if left_key and right_key and skills_related(left_key, right_key):
                return True
    return False


def _partial_bundle(left: SkillConcept, right: SkillConcept) -> bool:
    return False


def _explicitly_unrelated_pair(left: SkillConcept, right: SkillConcept) -> bool:
    keys = {
        left.canonical,
        right.canonical,
        canonical_skill_name(left.core),
        canonical_skill_name(right.core),
    }
    keys = {item for item in keys if item}
    for left_key, right_key in EXPLICITLY_UNRELATED:
        if left_key in keys and right_key in keys:
            return True
    return False


def _language_conflict(left: SkillConcept, right: SkillConcept) -> bool:
    left_langs = {skill for skill in left.mentioned_skills if skill in PROGRAMMING_LANGUAGES}
    right_langs = {skill for skill in right.mentioned_skills if skill in PROGRAMMING_LANGUAGES}
    if left.canonical in PROGRAMMING_LANGUAGES:
        left_langs.add(left.canonical)
    if right.canonical in PROGRAMMING_LANGUAGES:
        right_langs.add(right.canonical)
    return bool(left_langs and right_langs and left_langs.isdisjoint(right_langs))


def _job_title_like(concept: SkillConcept) -> bool:
    original = concept.original or ""
    words = original.split()
    if concept.canonical in PROGRAMMING_LANGUAGES:
        return False
    lowered = original.lower()
    if len(words) <= 6 and "&" in original:
        return True
    if len(words) <= 6 and any(
        marker in lowered
        for marker in ("engineer", "developer", "scientist", "manager", "analyst", "intern")
    ):
        return True
    if concept.mentioned_skills and len(words) > 6:
        return False
    return len(words) <= 4 and not concept.canonical


def _responsibility_phrase(concept: SkillConcept) -> bool:
    return len((concept.original or "").split()) >= 8


def _blocked_equivalent(left: SkillConcept, right: SkillConcept) -> bool:
    if _language_conflict(left, right) or _related_concepts(left, right):
        return True
    if _responsibility_phrase(left) and _job_title_like(right):
        return True
    if _responsibility_phrase(right) and _job_title_like(left):
        return True
    return False


def _requirement_supported_by_text(requirement: SkillConcept, text: str) -> bool:
    haystack = interpret_skill_text(text)
    if requirement.canonical and requirement.canonical in haystack.mentioned_skills:
        return True
    if requirement.canonical and haystack.canonical == requirement.canonical:
        return True
    folded = f" {haystack.folded} "
    if requirement.canonical and f" {requirement.canonical} " in folded:
        return True
    for skill in requirement.mentioned_skills:
        if f" {skill} " in folded:
            return True
    return False


def _combine_confidence(match_confidence: float, extraction_confidence: float | None) -> float:
    if extraction_confidence is None:
        return round(match_confidence, 3)
    return round(min(match_confidence, max(extraction_confidence, 0.0)), 3)


def _is_better(candidate: RequirementMatch, current: RequirementMatch) -> bool:
    candidate_rank = RELATIONSHIP_RANK[candidate.relationship]
    current_rank = RELATIONSHIP_RANK[current.relationship]
    if candidate_rank != current_rank:
        return candidate_rank > current_rank
    strength_rank = {
        "listed_skill": 4,
        "project_technology": 3,
        "evidence_record": 2,
        "project_description": 1,
        "experience_description": 1,
        "none": 0,
    }
    if strength_rank.get(candidate.evidence_strength, 0) != strength_rank.get(
        current.evidence_strength, 0
    ):
        return strength_rank.get(candidate.evidence_strength, 0) > strength_rank.get(
            current.evidence_strength, 0
        )
    return candidate.confidence > current.confidence


def relationship_score(relationship: str) -> float | None:
    if relationship == "equivalent":
        return FULL_MATCH_SCORE
    if relationship == "strongly_related":
        return STRONGLY_RELATED_SCORE
    if relationship == "partially_related":
        return PARTIALLY_RELATED_SCORE
    return None
