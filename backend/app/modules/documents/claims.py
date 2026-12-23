from __future__ import annotations

import re
from dataclasses import dataclass

from app.ai.drafting.schema import DraftClaim
from app.modules.documents.evidence import EvidenceItem

_NON_ALNUM = re.compile(r"[^a-z0-9+#]+")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_FACTUAL = re.compile(
    r"\b(experience with|skilled in|proficient in|worked (?:at|as)|"
    r"certified|fluent|degree in|i have|years of)\b",
    re.IGNORECASE,
)


def normalize(text: str) -> str:
    return " ".join(_NON_ALNUM.sub(" ", text.lower()).split())


def _contains_phrase(haystack: str, needle: str) -> bool:
    if not haystack or not needle:
        return False
    return f" {needle} " in f" {haystack} "


@dataclass(frozen=True)
class ClaimCheck:
    claim_text: str
    claim_kind: str
    validation_status: str
    evidence_id: str | None
    evidence_ref_type: str | None
    evidence_ref_id: str | None


def _match_evidence(claim_text: str, items: list[EvidenceItem]) -> EvidenceItem | None:
    claim_n = normalize(claim_text)
    if not claim_n:
        return None
    for item in items:
        label_n = normalize(item.label)
        text_n = normalize(item.text)
        if label_n and _contains_phrase(claim_n, label_n):
            return item
        if text_n and (_contains_phrase(claim_n, text_n) or _contains_phrase(text_n, claim_n)):
            return item
        # Match a distinctive evidence token of length >= 4 that is the whole claim subject.
        for token in text_n.split():
            if len(token) >= 4 and _contains_phrase(claim_n, token) and token == label_n:
                return item
    return None


def check_claim(claim: DraftClaim, evidence: list[EvidenceItem]) -> ClaimCheck:
    cited_ids = {item.strip() for item in claim.cited_evidence_ids if item and item.strip()}
    pool = evidence
    if cited_ids:
        cited = [
            item
            for item in evidence
            if item.id in cited_ids or (item.evidence_id and item.evidence_id in cited_ids)
        ]
        if not cited:
            return ClaimCheck(
                claim_text=claim.claim_text,
                claim_kind=claim.claim_kind,
                validation_status="unsupported",
                evidence_id=None,
                evidence_ref_type=None,
                evidence_ref_id=None,
            )
        pool = cited
    matched = _match_evidence(claim.claim_text, pool)
    if matched is None:
        return ClaimCheck(
            claim_text=claim.claim_text,
            claim_kind=claim.claim_kind,
            validation_status="unsupported",
            evidence_id=None,
            evidence_ref_type=None,
            evidence_ref_id=None,
        )
    evidence_uuid = matched.evidence_id or (
        matched.id if matched.entity_type == "evidence" else None
    )
    return ClaimCheck(
        claim_text=claim.claim_text,
        claim_kind=claim.claim_kind,
        validation_status="supported",
        evidence_id=evidence_uuid,
        evidence_ref_type=matched.entity_type,
        evidence_ref_id=matched.id if _looks_uuid(matched.id) else None,
    )


def _looks_uuid(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-fA-F-]{36}", value))


def extract_body_claims(body: str) -> list[DraftClaim]:
    claims: list[DraftClaim] = []
    for sentence in _SENTENCE.split(body.strip()):
        cleaned = sentence.strip()
        if cleaned and _FACTUAL.search(cleaned):
            claims.append(DraftClaim(claim_text=cleaned[:1000], claim_kind="other"))
    return claims


def validate_draft_claims(
    listed: list[DraftClaim],
    body: str,
    evidence: list[EvidenceItem],
) -> list[ClaimCheck]:
    seen: set[str] = set()
    results: list[ClaimCheck] = []
    for claim in [*listed, *extract_body_claims(body)]:
        key = normalize(claim.claim_text)
        if not key or key in seen:
            continue
        seen.add(key)
        results.append(check_claim(claim, evidence))
    return results
