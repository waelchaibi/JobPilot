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
