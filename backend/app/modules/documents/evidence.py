from __future__ import annotations

from dataclasses import dataclass

from app.modules.jobs.models import Job, JobRequirement
from app.modules.profile.models import CandidateProfile


@dataclass(frozen=True)
class EvidenceItem:
    id: str
    entity_type: str
    label: str
    text: str
    evidence_id: str | None = None


def _join(parts: list[str | None]) -> str:
    return " ".join(part.strip() for part in parts if part and part.strip())


def collect_profile_evidence(profile: CandidateProfile) -> list[EvidenceItem]:
    items: list[EvidenceItem] = []
    if profile.full_name:
        items.append(
            EvidenceItem(
                id=f"profile:{profile.id}:full_name",
                entity_type="profile",
                label="Full name",
                text=profile.full_name,
            )
        )
    if profile.location:
        items.append(
            EvidenceItem(
                id=f"profile:{profile.id}:location",
                entity_type="profile",
                label="Location",
                text=profile.location,
            )
        )
    if profile.professional_summary:
        items.append(
            EvidenceItem(
                id=f"profile:{profile.id}:summary",
                entity_type="profile",
                label="Professional summary",
                text=profile.professional_summary,
            )
        )
    for skill in profile.skills:
        items.append(
            EvidenceItem(
                id=str(skill.id),
                entity_type="skill",
                label=skill.name,
                text=_join([skill.name, skill.proficiency, skill.experience_level]),
            )
        )
    for evidence in profile.evidence:
        items.append(
            EvidenceItem(
                id=str(evidence.id),
                entity_type="evidence",
                label=evidence.title,
                text=_join([evidence.title, evidence.description, evidence.evidence_type]),
                evidence_id=str(evidence.id),
            )
        )
    for experience in profile.experience:
        dates = _join(
            [
                experience.start_date.isoformat() if experience.start_date else None,
                experience.end_date.isoformat() if experience.end_date else None,
            ]
        )
        items.append(
            EvidenceItem(
                id=str(experience.id),
                entity_type="experience",
                label=experience.job_title or experience.company or "Experience",
                text=_join(
                    [
                        experience.job_title,
                        experience.company,
                        experience.location,
                        dates,
                        experience.description,
                    ]
                ),
            )
        )
    for education in profile.education:
        dates = _join(
            [
                education.start_date.isoformat() if education.start_date else None,
                education.end_date.isoformat() if education.end_date else None,
            ]
        )
        items.append(
            EvidenceItem(
                id=str(education.id),
                entity_type="education",
                label=education.degree or education.institution or "Education",
                text=_join(
                    [
                        education.degree,
                        education.field_of_study,
                        education.institution,
                        dates,
                        education.description,
                    ]
                ),
            )
        )
    for project in profile.projects:
        technologies = ", ".join(project.technologies or [])
        items.append(
            EvidenceItem(
                id=str(project.id),
                entity_type="project",
                label=project.name or "Project",
                text=_join([project.name, project.description, technologies, project.outcomes]),
            )
        )
    languages = profile.preferences.languages if profile.preferences is not None else []
    for language in languages or []:
        if isinstance(language, str) and language.strip():
            items.append(
                EvidenceItem(
                    id=f"preference-language:{language.strip().lower()}",
                    entity_type="language_preference",
                    label=language.strip(),
                    text=language.strip(),
                )
            )
    return items


def render_evidence_block(items: list[EvidenceItem]) -> str:
    if not items:
        return "No candidate profile evidence is available."
    lines = []
    for item in items:
        lines.append(f"- id={item.id} type={item.entity_type} label={item.label}: {item.text}")
    return "\n".join(lines)


def map_requirements_to_evidence(
    requirements: list[JobRequirement], evidence: list[EvidenceItem]
) -> list[dict]:
    mapping = []
    blob = " ".join(item.text.lower() for item in evidence)
    for requirement in requirements:
        name = requirement.normalized_name or requirement.name.lower()
        supported = bool(name) and name in blob
        refs = [
            {"entity_type": item.entity_type, "entity_id": item.id, "label": item.label}
            for item in evidence
            if name and name in item.text.lower()
        ]
        mapping.append(
            {
                "requirement": requirement.name,
                "requirement_type": requirement.requirement_type,
                "supported": supported,
                "evidence_refs": refs,
            }
        )
    return mapping


def job_requirement_names(job: Job, requirements: list[JobRequirement]) -> list[str]:
    names = [item.name for item in requirements if item.name]
    if names:
        return names
    # Fall back to nothing invented from the raw listing; callers may scan later.
    _ = job
    return []
