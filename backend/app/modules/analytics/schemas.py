from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class WeeklyReportRead(ORMModel):
    id: UUID
    week_start: date
    trigger_type: str
    payload: dict[str, Any]
    generated_at: datetime
    created_at: datetime
    score_is_hiring_probability: bool = False
    submitted_externally: bool = False


class DashboardSummary(BaseModel):
    jobs_total: int
    jobs_shortlisted: int
    applications_total: int
    applications_by_status: dict[str, int]
    follow_ups_due: int
    unread_notifications: int
    score_is_hiring_probability: bool = False
    submitted_externally: bool = False


class DashboardActivityItem(BaseModel):
    id: str
    kind: str
    title: str
    occurred_at: datetime
    related_entity_type: str | None = None
    related_entity_id: UUID | None = None


class DashboardActivity(BaseModel):
    items: list[DashboardActivityItem]
