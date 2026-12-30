from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.applications.pipeline import APPLICATION_STATUSES, CANDIDATE_EVENT_TYPES


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ApplicationCreate(BaseModel):
    job_id: UUID
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("notes")
    @classmethod
    def strip_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ApplicationPatch(BaseModel):
    status: str | None = None
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in APPLICATION_STATUSES:
            raise ValueError("Unknown application status.")
        return value

    @field_validator("notes")
    @classmethod
    def strip_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ApplicationEventCreate(BaseModel):
    event_type: str
    description: str = Field(min_length=1, max_length=4000)
    event_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("event_type")
    @classmethod
    def validate_event_type(cls, value: str) -> str:
        if value not in CANDIDATE_EVENT_TYPES:
            raise ValueError("Unknown application event type.")
        return value

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Event description is required.")
        return cleaned


class FollowUpRequest(BaseModel):
    follow_up_at: datetime
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("follow_up_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("follow_up_at must include a timezone.")
        return value

    @field_validator("note")
    @classmethod
    def strip_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ApplicationEventRead(ORMModel):
    id: UUID
    application_id: UUID
    event_type: str
    description: str
    event_at: datetime
    metadata: dict[str, Any] = Field(default_factory=dict, validation_alias="metadata_json")
    created_at: datetime


class ApplicationRead(ORMModel):
    id: UUID
    job_id: UUID
    candidate_id: UUID
    status: str
    applied_at: datetime | None
    next_follow_up_at: datetime | None
    last_activity_at: datetime
    notes: str | None
    submitted_externally: bool
    created_at: datetime
    updated_at: datetime
    title: str | None = None
    company_name: str | None = None
    job_status: str | None = None
    allowed_next_statuses: list[str] = Field(default_factory=list)
    pipeline_disclaimer: str = (
        "Pipeline status is separate from execution. "
        "A candidate-recorded applied status is not portal confirmation."
    )


class ApplicationCollection(BaseModel):
    items: list[ApplicationRead]
    total: int
    skip: int
    limit: int


class ApplicationEventCollection(BaseModel):
    items: list[ApplicationEventRead]
    total: int


class InterviewPrepAccepted(BaseModel):
    run_id: UUID
    application_id: UUID
    job_id: UUID
    status: str
    submitted_externally: bool = False
    knows_interviewer_questions: bool = False


class InterviewPrepRunRead(ORMModel):
    id: UUID
    candidate_id: UUID
    application_id: UUID
    job_id: UUID
    status: str
    trigger_type: str
    prompt_name: str
    prompt_version: str
    schema_version: str
    provider: str | None
    model_name: str | None
    model_version: str | None
    usage_metadata: dict[str, Any]
    input_references: dict[str, Any]
    output_pack: dict[str, Any] | None
    knows_interviewer_questions: bool
    submitted_externally: bool
    error_code: str | None
    error_summary: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    disclaimer: str = (
        "These prompts are preparation material. They are not the interviewer's actual questions."
    )
