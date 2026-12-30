"""Verified-profile helpers used by preparation. Never writes profile rows."""

from __future__ import annotations

import hashlib
import re

from app.modules.documents.evidence import EvidenceItem, collect_profile_evidence
from app.modules.matching.snapshot import profile_snapshot_payload, stable_hash
from app.modules.profile.models import CandidateProfile

_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_NEGATION = re.compile(
    r"\b(not|never|no|without|hasn't|haven't|has not|have not|did not|does not)\b",
    re.IGNORECASE,
)


def profile_facts_hash(profile: CandidateProfile) -> str:
    payload = profile_snapshot_payload(profile)
    payload["full_name"] = profile.full_name
    payload["email"] = profile.email
    payload["phone"] = profile.phone
    payload["professional_summary"] = profile.professional_summary
    payload["updated_at"] = str(profile.updated_at)
    return stable_hash(payload)


def verified_skill_names(profile: CandidateProfile) -> set[str]:
    names = {skill.normalized_name for skill in profile.skills if skill.normalized_name}
    names.update(skill.name.strip().lower() for skill in profile.skills if skill.name)
    return {name for name in names if name}


def skill_is_verified(name: str, profile: CandidateProfile, evidence: list[EvidenceItem]) -> bool:
    needle = " ".join(name.lower().split())
    if not needle:
        return False
    if needle in verified_skill_names(profile):
        return True
    for item in evidence:
        if item.entity_type != "skill":
            continue
        label = " ".join(item.label.lower().split())
        if label == needle:
            return True
    return False


def _claims_unverified_skill(sentence: str, skill: str) -> bool:
    lowered = sentence.lower()
    needle = skill.lower().strip()
    if not needle or needle not in lowered:
        return False
    if _NEGATION.search(sentence):
        return False
    return True


def drop_unverified_skill_sentences(body: str, forbidden_skills: list[str]) -> str:
    if not body or not forbidden_skills:
        return body
    kept_lines: list[str] = []
    for line in body.splitlines():
        kept_sentences: list[str] = []
        for sentence in _SENTENCE.split(line.strip()) if line.strip() else [""]:
            if sentence and any(
                _claims_unverified_skill(sentence, skill) for skill in forbidden_skills if skill
            ):
                continue
            kept_sentences.append(sentence)
        kept_lines.append(" ".join(part for part in kept_sentences if part).strip())
    return "\n".join(kept_lines).strip()


def strip_unverified_skills_from_list_lines(body: str, forbidden_skills: list[str]) -> str:
    if not body or not forbidden_skills:
        return body
    forbidden = {skill.lower().strip() for skill in forbidden_skills if skill.strip()}
    cleaned_lines: list[str] = []
    for line in body.splitlines():
        if "," not in line:
            cleaned_lines.append(line)
            continue
        parts = [part.strip() for part in line.split(",")]
        kept = [part for part in parts if part.lower() not in forbidden]
        if kept and len(kept) != len(parts):
            cleaned_lines.append(", ".join(kept))
        elif not kept and any(part.lower() in forbidden for part in parts):
            continue
        else:
            cleaned_lines.append(line)
    return "\n".join(cleaned_lines).strip()


def sanitize_preparation_body(
    body: str, *, forbidden_skills: list[str], fallback: str
) -> str:
    cleaned = strip_unverified_skills_from_list_lines(body, forbidden_skills)
    cleaned = drop_unverified_skill_sentences(cleaned, forbidden_skills)
    return cleaned.strip() or fallback


def file_sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def collect_verified_evidence(profile: CandidateProfile) -> list[EvidenceItem]:
    return collect_profile_evidence(profile)
