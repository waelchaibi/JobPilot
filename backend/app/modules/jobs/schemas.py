from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

JOB_STATUSES = {"new", "shortlisted", "dismissed"}
SORT_FIELDS = {"first_seen_at", "published_at", "title", "company_name", "last_seen_at"}
MAX_DESCRIPTION_CHARS = 200_000


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def _strip_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


class JobImportRequest(BaseModel):
    url: str | None = Field(default=None, max_length=2048)
    text: str | None = None
    title: str | None = Field(default=None, max_length=500)
    company_name: str | None = Field(default=None, max_length=255)
    location_text: str | None = Field(default=None, max_length=255)
    country: str | None = Field(default=None, max_length=8)
    external_id: str | None = Field(default=None, max_length=255)
    published_at: datetime | None = None

    @field_validator("url", "title", "company_name", "location_text", "country", "external_id")
    @classmethod
    def strip_optional_fields(cls, value: str | None) -> str | None:
        return _strip_optional(value)

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.strip():
            raise ValueError("text must not be empty")
        if len(value) > MAX_DESCRIPTION_CHARS:
            raise ValueError("text is too long")
        return value

    @model_validator(mode="after")
    def require_url_or_text(self) -> "JobImportRequest":
        if not self.url and not self.text:
            raise ValueError("Provide a URL, pasted text, or both.")
        return self


class JobPatch(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    company_name: str | None = Field(default=None, max_length=255)
    location_text: str | None = Field(default=None, max_length=255)
    country: str | None = Field(default=None, max_length=8)
    work_arrangement: str | None = Field(default=None, max_length=50)
    contract_type: str | None = Field(default=None, max_length=50)
    seniority: str | None = Field(default=None, max_length=50)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    salary_currency: str | None = Field(default=None, min_length=3, max_length=3)
    salary_period: str | None = Field(default=None, max_length=20)
    language_requirements: list[str] | None = None

    @field_validator(
        "title",
        "company_name",
        "location_text",
        "country",
        "work_arrangement",
        "contract_type",
        "seniority",
        "salary_period",
    )
    @classmethod
    def strip_optional_fields(cls, value: str | None) -> str | None:
        return _strip_optional(value)


class JobDismissRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=2000)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str | None) -> str | None:
        return _strip_optional(value)


class JobListItem(ORMModel):
    id: UUID
    source_id: UUID | None
    external_id: str | None
    canonical_url: str | None
    title: str | None
    company_name: str | None
    location_text: str | None
    country: str | None
    work_arrangement: str | None
    contract_type: str | None
    seniority: str | None
    status: str
    published_at: datetime | None
    first_seen_at: datetime
    last_seen_at: datetime
    created_at: datetime
    updated_at: datetime


class JobRead(JobListItem):
    salary_min: int | None
    salary_max: int | None
    salary_currency: str | None
    salary_period: str | None
    language_requirements: list[str]
    original_description: str
    description_hash: str
    source_metadata: dict[str, Any]
    dismiss_reason: str | None


class JobImportResponse(BaseModel):
    created: bool
    job: JobRead


class JobCollectionPage(BaseModel):
    items: list[JobListItem]
    total: int
    skip: int
    limit: int


class JobAnalyzeAccepted(BaseModel):
    run_id: UUID
    job_id: UUID
    status: str


class JobRequirementRead(ORMModel):
    id: UUID
    job_id: UUID
    extraction_run_id: UUID
    name: str
    normalized_name: str
    requirement_type: str
    category: str
    importance: str | None
    evidence_text: str | None
    confidence: float | None
    extraction_version: str
    created_at: datetime


class ExtractedJobFields(BaseModel):
    title: str | None = None
    company_name: str | None = None
    location_text: str | None = None
    country: str | None = None
    work_arrangement: str | None = None
    contract_type: str | None = None
    seniority: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str | None = None
    salary_period: str | None = None
    language_requirements: list[str] | None = None
    required_experience: str | None = None
    education_requirements: str | None = None
    responsibilities: list[str] | None = None
    application_requirements: list[str] | None = None


class JobRequirementsRead(BaseModel):
    job_id: UUID
    extraction_run_id: UUID | None
    extraction_version: str | None
    extracted: ExtractedJobFields
    requirements: list[JobRequirementRead]


class ExtractionRunRead(ORMModel):
    id: UUID
    job_id: UUID
    status: str
    trigger_type: str
    started_at: datetime | None
    completed_at: datetime | None
    provider: str | None
    model_name: str | None
    model_version: str | None
    prompt_name: str
    prompt_version: str
    schema_version: str
    input_content_hash: str
    output_snapshot: dict[str, Any] | None
    error_code: str | None
    error_summary: str | None
    retry_of_run_id: UUID | None
    usage_metadata: dict[str, Any]
    created_at: datetime


class ExtractionRunCollection(BaseModel):
    items: list[ExtractionRunRead]
    total: int
