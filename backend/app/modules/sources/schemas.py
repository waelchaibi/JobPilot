from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class JobSourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    source_type: str
    enabled: bool
    configuration: dict[str, Any]
    last_success_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class JobSourcePatch(BaseModel):
    enabled: bool | None = None
    configuration: dict[str, Any] | None = None


class JobSourceCollection(BaseModel):
    items: list[JobSourceRead]
    total: int


class SourceFetchRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source_id: UUID
    status: str
    trigger_type: str
    celery_task_id: str | None
    started_at: datetime | None
    completed_at: datetime | None
    fetched_count: int
    created_count: int
    updated_count: int
    skipped_count: int
    error_code: str | None
    error_summary: str | None
    created_at: datetime


class SourceFetchRunCollection(BaseModel):
    items: list[SourceFetchRunRead]
    total: int
    skip: int
    limit: int


class DiscoveryAccepted(BaseModel):
    status: str
    trigger_type: str
    task_id: str | None = None
    source_ids: list[UUID] = Field(default_factory=list)
