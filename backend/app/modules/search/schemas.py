from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CADENCES = {"none", "daily", "weekly"}
DEFAULT_EXPERIENCE_PRIORITY = ["junior", "graduate", "entry-level", "0-2 years"]


class SearchQuery(BaseModel):
    role: str = Field(min_length=1, max_length=255)
    locations: list[str] = Field(min_length=1)
    experience_levels: list[str] = Field(default_factory=list)
    contract_types: list[str] = Field(default_factory=list)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    work_arrangements: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    company_preferences: list[str] = Field(default_factory=list)
    published_within_days: int | None = Field(default=None, ge=1, le=365)
    exclusions: list[str] = Field(default_factory=list)
    radius_km: int | None = Field(default=None, ge=1, le=500)
    prioritize_junior: bool = True
    save: bool = True
    cadence: str = "none"
    name: str | None = Field(default=None, max_length=255)

    @field_validator("role")
    @classmethod
    def strip_role(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("role is required")
        return cleaned

    @field_validator("locations")
    @classmethod
    def strip_locations(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item and item.strip()]
        if not cleaned:
            raise ValueError("at least one geographical area is required")
        return cleaned

    @field_validator("cadence")
    @classmethod
    def cadence_allowed(cls, value: str) -> str:
        if value not in CADENCES:
            raise ValueError("cadence must be none, daily, or weekly")
        return value

    @model_validator(mode="after")
    def salary_range(self) -> "SearchQuery":
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_min > self.salary_max
        ):
            raise ValueError("salary_min must be less than or equal to salary_max")
        return self

    def stored_query(self) -> dict[str, Any]:
        payload = self.model_dump()
        payload.pop("save", None)
        payload.pop("cadence", None)
        payload.pop("name", None)
        if not payload.get("experience_levels"):
            payload["default_experience_priority"] = list(DEFAULT_EXPERIENCE_PRIORITY)
        return payload


class SearchAccepted(BaseModel):
    run_id: UUID
    status: str
    stage: str
    saved_search_id: UUID | None = None
    task_id: str | None = None


class SearchRunSourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source_id: UUID
    status: str
    fetched_count: int
    kept_count: int
    attribution: str | None
    error_code: str | None
    error_summary: str | None
    started_at: datetime | None
    completed_at: datetime | None


class SearchRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    saved_search_id: UUID | None
    status: str
    stage: str
    trigger_type: str
    query: dict[str, Any]
    progress: dict[str, Any]
    discovered_count: int
    normalized_count: int
    duplicate_count: int
    analyzed_count: int
    scored_count: int
    result_count: int
    error_code: str | None
    error_summary: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    sources: list[SearchRunSourceRead] = Field(default_factory=list)


class SearchRunCollection(BaseModel):
    items: list[SearchRunRead]
    total: int
    skip: int
    limit: int


class SearchResultItem(BaseModel):
    job_id: UUID
    match_id: UUID | None
    rank: int
    junior_priority: bool
    overall_score: float | None
    technical_skills_compared: bool = False
    compatibility_status: str = "scored"
    coverage: float | None = None
    title: str | None
    company_name: str | None
    location_text: str | None
    country: str | None
    seniority: str | None
    work_arrangement: str | None
    canonical_url: str | None
    source_urls: list[str] = Field(default_factory=list)
    source_name: str | None
    attribution: list[str] = Field(default_factory=list)
    score_disclaimer: str
    score_is_hiring_probability: bool = False
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    recommendation: str | None = None


class SearchResultCollection(BaseModel):
    items: list[SearchResultItem]
    total: int
    run_id: UUID
    score_disclaimer: str
    score_is_hiring_probability: bool = False


class SavedSearchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    query: dict[str, Any]
    cadence: str
    enabled: bool
    notify_in_app: bool
    last_run_at: datetime | None
    created_at: datetime
    updated_at: datetime


class SavedSearchPatch(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    cadence: str | None = None
    enabled: bool | None = None
    notify_in_app: bool | None = None
    query: SearchQuery | None = None

    @field_validator("cadence")
    @classmethod
    def cadence_allowed(cls, value: str | None) -> str | None:
        if value is None:
            return value
        if value not in CADENCES:
            raise ValueError("cadence must be none, daily, or weekly")
        return value


class SavedSearchCollection(BaseModel):
    items: list[SavedSearchRead]
    total: int


class MarketReportRead(BaseModel):
    id: UUID
    search_run_id: UUID
    payload: dict[str, Any]
    created_at: datetime


class NotificationPreferenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    in_app_on_search_complete: bool
    in_app_on_recurring_search: bool


class NotificationPreferencePatch(BaseModel):
    in_app_on_search_complete: bool | None = None
    in_app_on_recurring_search: bool | None = None


class CvFacts(BaseModel):
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    professional_summary: str | None = None
    skills: list[str] = Field(default_factory=list)
    technical_skills: list[str] = Field(default_factory=list)
    programming_languages: list[str] = Field(default_factory=list)
    frameworks_and_tools: list[str] = Field(default_factory=list)
    experience: list[dict[str, Any]] = Field(default_factory=list)
    education: list[dict[str, Any]] = Field(default_factory=list)
    projects: list[dict[str, Any]] = Field(default_factory=list)
    certifications: list[dict[str, Any]] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    years_of_experience: str | None = None
    facts: list[dict[str, Any]] = Field(default_factory=list)

    def combined_skills(self) -> list[str]:
        combined: list[str] = []
        for item in [
            *self.skills,
            *self.technical_skills,
            *self.programming_languages,
            *self.frameworks_and_tools,
        ]:
            text = item.strip()
            if text and text not in combined:
                combined.append(text)
        return combined


class CvExtractionRead(BaseModel):
    id: UUID
    document_id: UUID
    status: str
    extracted_facts: dict[str, Any] | None
    verified: bool
    verified_at: datetime | None
    error_summary: str | None
    error_code: str | None = None
    provider: str | None = None
    model_name: str | None = None
    authoritative: bool = False


class CvVerifyRequest(BaseModel):
    facts: CvFacts
    confirm: bool = True
    overwrite_existing: bool = False
