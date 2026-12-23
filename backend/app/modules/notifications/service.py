import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.notifications.models import Notification

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(UTC)


def list_notifications(
    db: Session, *, skip: int, limit: int, unread_only: bool = False
) -> tuple[list[Notification], int]:
    filters = []
    if unread_only:
        filters.append(Notification.read_at.is_(None))
    total = db.scalar(select(func.count()).select_from(Notification).where(*filters))
    items = list(
        db.scalars(
            select(Notification)
            .where(*filters)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
            .offset(skip)
            .limit(limit)
        )
    )
    return items, int(total or 0)


def get_notification(db: Session, notification_id: UUID) -> Notification:
    notification = db.get(Notification, notification_id)
    if notification is None:
        raise AppError(404, "NOTIFICATION_NOT_FOUND", "The requested notification does not exist.")
    return notification


def mark_notification_read(db: Session, notification_id: UUID, read: bool = True) -> Notification:
    notification = get_notification(db, notification_id)
    notification.read_at = _now() if read else None
    db.commit()
    db.refresh(notification)
    return notification


def create_notification(
    db: Session,
    *,
    notification_type: str,
    title: str,
    message: str,
    related_entity_type: str | None = None,
    related_entity_id: UUID | None = None,
    dedupe_key: str | None = None,
) -> Notification | None:
    if dedupe_key:
        existing = db.scalar(select(Notification).where(Notification.dedupe_key == dedupe_key))
        if existing is not None:
            return None
    notification = Notification(
        notification_type=notification_type,
        title=title,
        message=message,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        dedupe_key=dedupe_key,
    )
    db.add(notification)
    db.flush()
    logger.info("Created notification type=%s", notification_type)
    return notification
