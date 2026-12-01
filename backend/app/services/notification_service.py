"""In-app notification service for exception, approval, and verification alerts."""

import uuid
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.core.exceptions import NotFoundError
from app.models.notification import Notification
from app.models.user import User


def create_notification(
    db: Session,
    *,
    organization_id: uuid.UUID,
    notification_type: str,
    title: str,
    message: str,
    entity_type: str,
    entity_id: str,
    severity: str = "info",
    user_id: uuid.UUID | None = None,
    target_role: str | None = None,
) -> Notification:
    """Create a notification record inside the current transaction."""
    notif = Notification(
        organization_id=organization_id,
        user_id=user_id,
        target_role=target_role,
        notification_type=notification_type,
        severity=severity,
        title=title[:255],
        message=message,
        entity_type=entity_type,
        entity_id=entity_id,
        is_read=False,
    )
    db.add(notif)
    return notif


def _visibility_filter(user: User):
    user_match = or_(Notification.user_id.is_(None), Notification.user_id == user.id)
    if user.role == "admin":
        return user_match
    role_match = or_(Notification.target_role.is_(None), Notification.target_role == user.role)
    return user_match & role_match


def list_notifications(
    db: Session,
    *,
    user: User,
    unread_only: bool = False,
    limit: int = 30,
) -> list[Notification]:
    """List notifications visible to the authenticated user within their organization."""
    stmt = select(Notification).where(
        Notification.organization_id == user.organization_id,
        _visibility_filter(user),
    )
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    stmt = stmt.order_by(Notification.created_at.desc()).limit(limit)
    return list(db.scalars(stmt).all())


def get_unread_count(db: Session, *, user: User) -> int:
    """Return unread notification count for the authenticated user."""
    count = db.scalar(
        select(func.count(Notification.id)).where(
            Notification.organization_id == user.organization_id,
            Notification.is_read.is_(False),
            _visibility_filter(user),
        )
    )
    return int(count or 0)


def mark_notification_read(
    db: Session,
    *,
    notification_id: uuid.UUID,
    user: User,
) -> Notification:
    """Mark a single notification as read."""
    notif = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.organization_id == user.organization_id,
            _visibility_filter(user),
        )
    )
    if notif is None:
        raise NotFoundError("Notification not found")
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = utc_now()
        notif.updated_at = utc_now()
        db.commit()
        db.refresh(notif)
    return notif


def mark_all_notifications_read(db: Session, *, user: User) -> int:
    """Mark all visible unread notifications as read for the user."""
    now = utc_now()
    res = db.execute(
        update(Notification)
        .where(
            Notification.organization_id == user.organization_id,
            Notification.is_read.is_(False),
            _visibility_filter(user),
        )
        .values(is_read=True, read_at=now, updated_at=now)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return int(res.rowcount or 0)
