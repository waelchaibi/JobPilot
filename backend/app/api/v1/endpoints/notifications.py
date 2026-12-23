from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.modules.notifications import service
from app.modules.notifications.schemas import (
    NotificationCollection,
    NotificationPatch,
    NotificationRead,
)

router = APIRouter()


@router.get("/notifications", response_model=NotificationCollection)
def list_notifications(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    unread_only: bool = False,
    db: Session = Depends(get_db),
) -> NotificationCollection:
    items, total = service.list_notifications(db, skip=skip, limit=limit, unread_only=unread_only)
    return NotificationCollection(
        items=[NotificationRead.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.patch("/notifications/{notification_id}", response_model=NotificationRead)
def patch_notification(
    notification_id: UUID,
    payload: NotificationPatch | None = None,
    db: Session = Depends(get_db),
) -> NotificationRead:
    body = payload or NotificationPatch()
    return NotificationRead.model_validate(
        service.mark_notification_read(db, notification_id, body.read)
    )
