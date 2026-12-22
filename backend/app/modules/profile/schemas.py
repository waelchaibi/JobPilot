from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

EVIDENCE_TYPES = {"project", "employment", "education", "certification", "other"}
PROFICIENCY_VALUES = {"beginner", "intermediate", "advanced", "expert", "unspecified"}


def normalize_skill_name(name: str) -> str:
    return " ".join(name.strip().lower().split())


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PreferencesWrite(BaseModel):
    target_roles: list[str] = Field(default_factory=list)
    target_countries: list[str] = Field(default_factory=list)
    contract_types: list[str] = Field(default_factory=list)
    work_arrangements: list[str] = Field(default_factory=list)
    seniority_levels: list[str] = Field(default_factory=list)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    salary_currency: str | None = Field(default=None, min_length=3, max_length=3)
    languages: list[str] = Field(default_factory=list)
    matching_weights: dict[str, Any] | None = None

    @model_validator(mode="after")
    def salary_range(self) -> "PreferencesWrite":
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_min > self.salary_max
        ):
            raise ValueError("salary_min must be less than or equal to salary_max")
        return self


class PreferencesPatch(BaseModel):
    target_roles: list[str] | None = None
    target_countries: list[str] | None = None
    contract_types: list[str] | None = None
    work_arrangements: list[str] | None = None
    seniority_levels: list[str] | None = None
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    salary_currency: str | None = Field(default=None, min_length=3, max_length=3)
    languages: list[str] | None = None
    matching_weights: dict[str, Any] | None = None


class PreferencesRead(ORMModel):
    id: UUID
    candidate_id: UUID
    target_roles: list[str]
    target_countries: list[str]
    contract_types: list[str]
    work_arrangements: list[str]
    seniority_levels: list[str]
    salary_min: int | None
    salary_max: int | None
    salary_currency: str | None
    languages: list[str]
    matching_weights: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class SkillWrite(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    proficiency: str | None = None
    experience_level: str | None = Field(default=None, max_length=50)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("name must not be empty")
        return cleaned

    @field_validator("proficiency")
    @classmethod
    def proficiency_allowed(cls, value: str | None) -> str | None:
        if value is None:
            return value
        if value not in PROFICIENCY_VALUES:
            raise ValueError("proficiency must be a self-assessed label")
        return value


class SkillPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    proficiency: str | None = None
    experience_level: str | None = Field(default=None, max_length=50)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("name must not be empty")
        return cleaned

    @field_validator("proficiency")
    @classmethod
    def proficiency_allowed(cls, value: str | None) -> str | None:
        if value is None:
            return value
        if value not in PROFICIENCY_VALUES:
            raise ValueError("proficiency must be a self-assessed label")
        return value


class SkillRead(ORMModel):
    id: UUID
    candidate_id: UUID
    name: str
    normalized_name: str
    proficiency: str | None
    experience_level: str | None
    created_at: datetime
    updated_at: datetime


class EvidenceWrite(BaseModel):
    skill_id: UUID | None = None
    evidence_type: str
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    source_document_id: UUID | None = None
    verified_by_candidate: bool = False

    @field_validator("evidence_type")
    @classmethod
    def evidence_type_allowed(cls, value: str) -> str:
        if value not in EVIDENCE_TYPES:
            raise ValueError("unsupported evidence_type")
        return value

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("title must not be empty")
        return cleaned


class EvidenceRead(ORMModel):
    id: UUID
    candidate_id: UUID
    skill_id: UUID | None
    evidence_type: str
    title: str
    description: str | None
    source_document_id: UUID | None
    verified_by_candidate: bool
    created_at: datetime
    updated_at: datetime


class ExperienceWrite(BaseModel):
    id: UUID | None = None
    company: str | None = Field(default=None, max_length=255)
    job_title: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=255)
    start_date: date | None = None
    end_date: date | None = None
    description: str | None = None


class ExperienceRead(ORMModel):
    id: UUID
    candidate_id: UUID
    company: str | None
    job_title: str | None
    location: str | None
    start_date: date | None
    end_date: date | None
    description: str | None
    created_at: datetime
    updated_at: datetime


class EducationWrite(BaseModel):
    id: UUID | None = None
    institution: str | None = Field(default=None, max_length=255)
    degree: str | None = Field(default=None, max_length=255)
    field_of_study: str | None = Field(default=None, max_length=255)
    start_date: date | None = None
    end_date: date | None = None
    description: str | None = None


class EducationRead(ORMModel):
    id: UUID
    candidate_id: UUID
    institution: str | None
    degree: str | None
    field_of_study: str | None
    start_date: date | None
    end_date: date | None
    description: str | None
    created_at: datetime
    updated_at: datetime


class ProjectWrite(BaseModel):
    id: UUID | None = None
    name: str | None = Field(default=None, max_length=255)
    description: str | None = None
    technologies: list[str] = Field(default_factory=list)
    url: str | None = Field(default=None, max_length=2048)
    outcomes: str | None = None


class ProjectRead(ORMModel):
    id: UUID
    candidate_id: UUID
    name: str | None
    description: str | None
    technologies: list[str]
    url: str | None
    outcomes: str | None
    created_at: datetime
    updated_at: datetime


class ProfileReplace(BaseModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    location: str | None = Field(default=None, max_length=255)
    professional_summary: str | None = None
    preferences: PreferencesWrite | None = None
    experience: list[ExperienceWrite] | None = None
    education: list[EducationWrite] | None = None
    projects: list[ProjectWrite] | None = None


class ProfilePatch(BaseModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    location: str | None = Field(default=None, max_length=255)
    professional_summary: str | None = None
    preferences: PreferencesPatch | None = None
    experience: list[ExperienceWrite] | None = None
    education: list[EducationWrite] | None = None
    projects: list[ProjectWrite] | None = None


class ProfileRead(ORMModel):
    id: UUID
    full_name: str | None
    email: str | None
    phone: str | None
    location: str | None
    professional_summary: str | None
    created_at: datetime
    updated_at: datetime
    preferences: PreferencesRead
    skills: list[SkillRead]
    evidence: list[EvidenceRead]
    experience: list[ExperienceRead]
    education: list[EducationRead]
    projects: list[ProjectRead]


class CollectionPage(BaseModel):
    items: list[Any]
    total: int
    skip: int
    limit: int
