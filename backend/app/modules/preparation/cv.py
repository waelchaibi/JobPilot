"""Tailor a CV from verified profile facts only."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from app.ai.drafting.schema import DraftClaim
from app.ai.preparation.schema import TailoredCvResult
from app.ai.prompts.loader import load_tailor_cv_prompt, render_preparation_user_prompt
from app.ai.providers.base import LLMProvider, LLMProviderError, StructuredGenerationRequest
from app.config import get_settings
from app.modules.documents.claims import validate_draft_claims
from app.modules.documents.evidence import EvidenceItem, render_evidence_block
from app.modules.preparation.facts import sanitize_preparation_body, skill_is_verified
from app.modules.profile.models import CandidateProfile


def _ordered_skills(profile: CandidateProfile, analysis: dict[str, Any]) -> list[str]:
    verified = [skill.name for skill in profile.skills if skill.name]
    wanted = [
        str(item.get("name") or "")
        for item in analysis.get("requirements") or []
        if skill_is_verified(str(item.get("name") or ""), profile, [])
        or skill_is_verified(str(item.get("normalized_name") or ""), profile, [])
    ]
    ordered: list[str] = []
    for name in wanted + verified:
        if name and name not in ordered:
            ordered.append(name)
    return ordered


def build_verified_cv_body(profile: CandidateProfile, analysis: dict[str, Any]) -> str:
    lines: list[str] = []
    if profile.full_name:
        lines.append(profile.full_name)
    contact = " · ".join(part for part in [profile.location, profile.phone] if part)
    if contact:
        lines.append(contact)
    if profile.professional_summary:
        lines.extend(["", "Summary", profile.professional_summary])
    skills = _ordered_skills(profile, analysis)
    if skills:
        lines.extend(["", "Skills", ", ".join(skills)])
    if profile.experience:
        lines.extend(["", "Experience"])
        for item in profile.experience:
            header = " | ".join(
                part for part in [item.job_title, item.company, item.location] if part
            )
            dates = " – ".join(
                part.isoformat() for part in [item.start_date, item.end_date] if part
            )
            lines.append(" ".join(part for part in [header, dates] if part))
            if item.description:
                lines.append(item.description)
    if profile.education:
        lines.extend(["", "Education"])
        for item in profile.education:
            header = " | ".join(
                part
                for part in [item.degree, item.field_of_study, item.institution]
                if part
            )
            lines.append(header)
            if item.description:
                lines.append(item.description)
    if profile.projects:
        lines.extend(["", "Projects"])
        for item in profile.projects:
            tech = ", ".join(item.technologies or [])
            title = item.name or "Project"
            lines.append(f"{title} ({tech})" if tech else title)
            if item.description:
                lines.append(item.description)
            if item.outcomes:
                lines.append(item.outcomes)
    languages = profile.preferences.languages if profile.preferences is not None else []
    if languages:
        lines.extend(["", "Languages", ", ".join(str(item) for item in languages)])
    lines.extend(["", "This tailored CV uses only verified profile facts."])
    return "\n".join(lines).strip()


def _claims_from_profile(profile: CandidateProfile) -> list[DraftClaim]:
    claims: list[DraftClaim] = []
    for skill in profile.skills:
        claims.append(
            DraftClaim(
                claim_text=f"Skill: {skill.name}",
                claim_kind="skill",
                cited_evidence_ids=[str(skill.id)],
            )
        )
    for item in profile.experience:
        label = item.job_title or item.company or "Experience"
        claims.append(
            DraftClaim(
                claim_text=f"Experience: {label}",
                claim_kind="experience",
                cited_evidence_ids=[str(item.id)],
            )
        )
    return claims


def tailor_cv(
    provider: LLMProvider,
    *,
    profile: CandidateProfile,
    analysis: dict[str, Any],
    evidence: list[EvidenceItem],
) -> tuple[TailoredCvResult, dict]:
    settings = get_settings()
    fallback_body = build_verified_cv_body(profile, analysis)
    context = {
        "job_title": analysis.get("title"),
        "company_name": analysis.get("company_name"),
        "job_description": analysis.get("original_description"),
        "requirements": analysis.get("requirements") or [],
        "evidence": [
            {
                "id": item.id,
                "entity_type": item.entity_type,
                "label": item.label,
                "text": item.text,
            }
            for item in evidence
        ],
        "verified_cv_body": fallback_body,
    }
    request = StructuredGenerationRequest(
        system_prompt=load_tailor_cv_prompt(),
        user_prompt=render_preparation_user_prompt(
            job_description=str(analysis.get("original_description") or ""),
            evidence_block=render_evidence_block(evidence),
            instruction="Tailor a CV using only the verified candidate evidence.",
        ),
        schema=TailoredCvResult,
        timeout_seconds=settings.llm_timeout_seconds,
        untrusted_text=str(analysis.get("original_description") or ""),
        purpose="tailor_cv",
        context=context,
    )
    generation = provider.generate_structured(request)
    try:
        result = TailoredCvResult.model_validate(generation.data)
    except ValidationError as exc:
        raise LLMProviderError(
            "PREPARATION_SCHEMA_INVALID",
            "The tailored CV output did not match the required schema.",
        ) from exc
    forbidden = [gap for gap in analysis.get("gaps") or [] if gap]
    body = sanitize_preparation_body(
        result.body, forbidden_skills=forbidden, fallback=fallback_body
    )
    # Keep the deterministic verified body when a live draft dropped required identity facts.
    if profile.full_name and profile.full_name not in body:
        body = fallback_body
    claims = result.claims or _claims_from_profile(profile)
    checked = validate_draft_claims(claims, body, evidence)
    metadata = {
        "provider": provider.name,
        "model_name": generation.model_name,
        "model_version": generation.model_version,
        "usage": generation.usage.as_dict(),
        "claims": checked,
    }
    return TailoredCvResult(title=result.title, body=body, claims=claims), metadata
