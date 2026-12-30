from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.execution.lifecycle import POLICY_MODES


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PolicyRead(BaseModel):
    mode: str
    paused: bool
    disabled: bool
    adapters: list[dict[str, Any]]
    updated_at: datetime | None = None


class PolicyWrite(BaseModel):
    mode: str | None = None
    paused: bool | None = None
    disabled: bool | None = None

    @field_validator("mode")
    @classmethod
    def validate_mode(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in POLICY_MODES:
            raise ValueError("Unknown execution policy mode.")
        return value


class ExecutionCreate(BaseModel):
    destination_url: str | None = Field(default=None, max_length=2048)


class ExecutionAnswersWrite(BaseModel):
    answers: list[dict[str, str]]


class ExecutionRunAccepted(BaseModel):
    run_id: UUID
    execution_id: UUID
    job_id: UUID
    status: str
    action: str


class ExecutionRunRead(ORMModel):
    id: UUID
    execution_id: UUID
    job_id: UUID
    action: str
    status: str
    adapter_key: str
    error_code: str | None = None
    error_summary: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class ExecutionEvidenceRead(BaseModel):
    id: UUID
    kind: str
    confirmation_id: str | None = None
    final_url: str | None = None
    reliable: bool
    created_at: datetime
    has_screenshot: bool


class ExecutionListItem(BaseModel):
    id: UUID
    job_id: UUID
    preparation_id: UUID
    status: str
    adapter_key: str
    destination_url: str
    title: str | None = None
    company_name: str | None = None
    updated_at: datetime


class ExecutionCollection(BaseModel):
    items: list[ExecutionListItem]
    total: int
    skip: int
    limit: int
