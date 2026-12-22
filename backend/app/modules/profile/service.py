from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError
from app.modules.profile.models import (
    CandidateEvidence,
    CandidatePreferences,
    CandidateProfile,
    CandidateSkill,
    Education,
    Experience,
    Project,
)
from app.modules.profile.schemas import (
    EducationWrite,
    EvidenceWrite,
    ExperienceWrite,
    PreferencesPatch,
    PreferencesWrite,
    ProfilePatch,
    ProfileReplace,
    ProjectWrite,
    SkillPatch,
    SkillWrite,
    normalize_skill_name,
)


def _now() -> datetime:
    return datetime.now(UTC)


def _profile_query():
    return select(CandidateProfile).options(
        selectinload(CandidateProfile.preferences),
        selectinload(CandidateProfile.skills),
        selectinload(CandidateProfile.evidence),
        selectinload(CandidateProfile.experience),
        selectinload(CandidateProfile.education),
        selectinload(CandidateProfile.projects),
    )


def get_or_create_profile(db: Session) -> CandidateProfile:
    profile = db.scalars(_profile_query()).first()
    if profile is not None:
        if profile.preferences is None:
            profile.preferences = CandidatePreferences()
            db.commit()
            db.refresh(profile)
            profile = db.scalars(_profile_query()).first()
        return profile

    profile = CandidateProfile()
    profile.preferences = CandidatePreferences()
    db.add(profile)
    db.commit()
    return db.scalars(_profile_query()).one()


def _touch(profile: CandidateProfile) -> None:
    profile.updated_at = _now()


def _apply_preferences_replace(prefs: CandidatePreferences, data: PreferencesWrite) -> None:
    prefs.target_roles = data.target_roles
    prefs.target_countries = data.target_countries
    prefs.contract_types = data.contract_types
    prefs.work_arrangements = data.work_arrangements
    prefs.seniority_levels = data.seniority_levels
    prefs.salary_min = data.salary_min
    prefs.salary_max = data.salary_max
    prefs.salary_currency = data.salary_currency.upper() if data.salary_currency else None
    prefs.languages = data.languages
    prefs.matching_weights = data.matching_weights
    prefs.updated_at = _now()


def _apply_preferences_patch(prefs: CandidatePreferences, data: PreferencesPatch) -> None:
    payload = data.model_dump(exclude_unset=True)
    if "salary_currency" in payload and payload["salary_currency"]:
        payload["salary_currency"] = payload["salary_currency"].upper()
    for key, value in payload.items():
        setattr(prefs, key, value)
    if (
        prefs.salary_min is not None
        and prefs.salary_max is not None
        and prefs.salary_min > prefs.salary_max
    ):
        raise AppError(
            422, "VALIDATION_ERROR", "salary_min must be less than or equal to salary_max"
        )
    prefs.updated_at = _now()


def _replace_experience(profile: CandidateProfile, items: list[ExperienceWrite]) -> None:
    profile.experience.clear()
    for item in items:
        profile.experience.append(
            Experience(
                company=item.company,
                job_title=item.job_title,
                location=item.location,
                start_date=item.start_date,
                end_date=item.end_date,
                description=item.description,
            )
        )


def _replace_education(profile: CandidateProfile, items: list[EducationWrite]) -> None:
    profile.education.clear()
    for item in items:
        profile.education.append(
            Education(
                institution=item.institution,
                degree=item.degree,
                field_of_study=item.field_of_study,
                start_date=item.start_date,
                end_date=item.end_date,
                description=item.description,
            )
        )


def _replace_projects(profile: CandidateProfile, items: list[ProjectWrite]) -> None:
    profile.projects.clear()
    for item in items:
        profile.projects.append(
            Project(
                name=item.name,
                description=item.description,
                technologies=item.technologies,
                url=item.url,
                outcomes=item.outcomes,
            )
        )


def replace_profile(db: Session, data: ProfileReplace) -> CandidateProfile:
    profile = get_or_create_profile(db)
    profile.full_name = data.full_name
    profile.email = str(data.email) if data.email else None
    profile.phone = data.phone
    profile.location = data.location
    profile.professional_summary = data.professional_summary
    if data.preferences is not None:
        _apply_preferences_replace(profile.preferences, data.preferences)
    if data.experience is not None:
        _replace_experience(profile, data.experience)
    if data.education is not None:
        _replace_education(profile, data.education)
    if data.projects is not None:
        _replace_projects(profile, data.projects)
    _touch(profile)
    db.commit()
    return get_or_create_profile(db)


def patch_profile(db: Session, data: ProfilePatch) -> CandidateProfile:
    profile = get_or_create_profile(db)
    payload = data.model_dump(exclude_unset=True)
    for field in ("full_name", "phone", "location", "professional_summary"):
        if field in payload:
            setattr(profile, field, payload[field])
    if "email" in payload:
        profile.email = str(data.email) if data.email else None
    if data.preferences is not None:
        _apply_preferences_patch(profile.preferences, data.preferences)
    if data.experience is not None:
        _replace_experience(profile, data.experience)
    if data.education is not None:
        _replace_education(profile, data.education)
    if data.projects is not None:
        _replace_projects(profile, data.projects)
    _touch(profile)
    db.commit()
    return get_or_create_profile(db)


def list_skills(db: Session, skip: int, limit: int) -> tuple[list[CandidateSkill], int]:
    profile = get_or_create_profile(db)
    total = db.scalar(
        select(func.count())
        .select_from(CandidateSkill)
        .where(CandidateSkill.candidate_id == profile.id)
    )
    items = list(
        db.scalars(
            select(CandidateSkill)
            .where(CandidateSkill.candidate_id == profile.id)
            .order_by(CandidateSkill.created_at)
            .offset(skip)
            .limit(limit)
        )
    )
    return items, int(total or 0)


def add_skill(db: Session, data: SkillWrite) -> CandidateSkill:
    profile = get_or_create_profile(db)
    normalized = normalize_skill_name(data.name)
    existing = db.scalar(
        select(CandidateSkill).where(
            CandidateSkill.candidate_id == profile.id,
            CandidateSkill.normalized_name == normalized,
        )
    )
    if existing is not None:
        raise AppError(409, "SKILL_EXISTS", "A skill with this name already exists.")
    skill = CandidateSkill(
        candidate_id=profile.id,
        name=data.name,
        normalized_name=normalized,
        proficiency=data.proficiency,
        experience_level=data.experience_level,
    )
    db.add(skill)
    _touch(profile)
    db.commit()
    db.refresh(skill)
    return skill


def _get_skill(db: Session, skill_id: UUID) -> CandidateSkill:
    profile = get_or_create_profile(db)
    skill = db.scalar(
        select(CandidateSkill).where(
            CandidateSkill.id == skill_id, CandidateSkill.candidate_id == profile.id
        )
    )
    if skill is None:
        raise AppError(404, "SKILL_NOT_FOUND", "The requested skill does not exist.")
    return skill


def update_skill(db: Session, skill_id: UUID, data: SkillPatch) -> CandidateSkill:
    profile = get_or_create_profile(db)
    skill = _get_skill(db, skill_id)
    payload = data.model_dump(exclude_unset=True)
    if "name" in payload and payload["name"] is not None:
        normalized = normalize_skill_name(payload["name"])
        conflict = db.scalar(
            select(CandidateSkill).where(
                CandidateSkill.candidate_id == profile.id,
                CandidateSkill.normalized_name == normalized,
                CandidateSkill.id != skill.id,
            )
        )
        if conflict is not None:
            raise AppError(409, "SKILL_EXISTS", "A skill with this name already exists.")
        skill.name = payload["name"]
        skill.normalized_name = normalized
    if "proficiency" in payload:
        skill.proficiency = payload["proficiency"]
    if "experience_level" in payload:
        skill.experience_level = payload["experience_level"]
    skill.updated_at = _now()
    _touch(profile)
    db.commit()
    db.refresh(skill)
    return skill


def delete_skill(db: Session, skill_id: UUID) -> None:
    profile = get_or_create_profile(db)
    skill = _get_skill(db, skill_id)
    db.delete(skill)
    _touch(profile)
    db.commit()


def list_evidence(db: Session, skip: int, limit: int) -> tuple[list[CandidateEvidence], int]:
    profile = get_or_create_profile(db)
    total = db.scalar(
        select(func.count())
        .select_from(CandidateEvidence)
        .where(CandidateEvidence.candidate_id == profile.id)
    )
    items = list(
        db.scalars(
            select(CandidateEvidence)
            .where(CandidateEvidence.candidate_id == profile.id)
            .order_by(CandidateEvidence.created_at)
            .offset(skip)
            .limit(limit)
        )
    )
    return items, int(total or 0)


def add_evidence(db: Session, data: EvidenceWrite) -> CandidateEvidence:
    profile = get_or_create_profile(db)
    if data.skill_id is not None:
        _get_skill(db, data.skill_id)
    evidence = CandidateEvidence(
        candidate_id=profile.id,
        skill_id=data.skill_id,
        evidence_type=data.evidence_type,
        title=data.title,
        description=data.description,
        source_document_id=data.source_document_id,
        verified_by_candidate=data.verified_by_candidate,
    )
    db.add(evidence)
    _touch(profile)
    db.commit()
    db.refresh(evidence)
    return evidence
