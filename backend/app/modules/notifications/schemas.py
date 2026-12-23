from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class NotificationRead(ORMModel):
    id: UUID
    notification_type: str
    title: str
    message: str
    related_entity_type: str | None
    related_entity_id: UUID | None
    read_at: datetime | None
    created_at: datetime


class NotificationCollection(BaseModel):
    items: list[NotificationRead]
    total: int
    skip: int
    limit: int


class NotificationPatch(BaseModel):
    read: bool = True
