"""Draft a cover letter from verified profile facts only."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from app.ai.drafting.schema import DraftClaim
from app.ai.preparation.schema import CoverLetterResult
from app.ai.prompts.loader import load_cover_letter_prompt, render_preparation_user_prompt
from app.ai.providers.base import LLMProvider, LLMProviderError, StructuredGenerationRequest
from app.config import get_settings
from app.modules.documents.claims import validate_draft_claims
from app.modules.documents.evidence import EvidenceItem, render_evidence_block
from app.modules.preparation.facts import sanitize_preparation_body
from app.modules.profile.models import CandidateProfile


def build_verified_letter_body(profile: CandidateProfile, analysis: dict[str, Any]) -> str:
    title = analysis.get("title") or "the advertised role"
    company = analysis.get("company_name") or "the employer"
    lines = [
        f"I am writing to apply for {title} at {company}.",
        "The statements below use only facts from the verified candidate profile.",
    ]
    if profile.professional_summary:
        lines.append(profile.professional_summary)
    skills = [skill.name for skill in profile.skills if skill.name]
    if skills:
        lines.append("Verified skills: " + ", ".join(skills) + ".")
    for item in profile.experience:
        role = item.job_title or "a documented role"
        company_name = item.company or "a documented employer"
        lines.append(f"I worked as {role} at {company_name}.")
    lines.append("This draft is for candidate review and has not been submitted.")
    return "\n".join(lines)


def draft_cover_letter(
    provider: LLMProvider,
    *,
    profile: CandidateProfile,
    analysis: dict[str, Any],
    evidence: list[EvidenceItem],
) -> tuple[CoverLetterResult, dict]:
    settings = get_settings()
    fallback_body = build_verified_letter_body(profile, analysis)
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
        "verified_letter_body": fallback_body,
        "verified_skills": [skill.name for skill in profile.skills if skill.name],
    }
    request = StructuredGenerationRequest(
        system_prompt=load_cover_letter_prompt(),
        user_prompt=render_preparation_user_prompt(
            job_description=str(analysis.get("original_description") or ""),
            evidence_block=render_evidence_block(evidence),
            instruction="Draft a cover letter using only the verified candidate evidence.",
        ),
        schema=CoverLetterResult,
        timeout_seconds=settings.llm_timeout_seconds,
        untrusted_text=str(analysis.get("original_description") or ""),
        purpose="draft_cover_letter",
        context=context,
    )
    generation = provider.generate_structured(request)
    try:
        result = CoverLetterResult.model_validate(generation.data)
    except ValidationError as exc:
        raise LLMProviderError(
            "PREPARATION_SCHEMA_INVALID",
            "The cover letter output did not match the required schema.",
        ) from exc
    forbidden = [gap for gap in analysis.get("gaps") or [] if gap]
    body = sanitize_preparation_body(
        result.body, forbidden_skills=forbidden, fallback=fallback_body
    )
    if "has not been submitted" not in body:
        body = body.rstrip() + "\nThis draft is for candidate review and has not been submitted."
    claims = result.claims or [
        DraftClaim(
            claim_text=f"Skill: {skill.name}",
            claim_kind="skill",
            cited_evidence_ids=[str(skill.id)],
        )
        for skill in profile.skills
    ]
    checked = validate_draft_claims(claims, body, evidence)
    metadata = {
        "provider": provider.name,
        "model_name": generation.model_name,
        "model_version": generation.model_version,
        "usage": generation.usage.as_dict(),
        "claims": checked,
    }
    return CoverLetterResult(title=result.title, body=body, claims=claims), metadata
