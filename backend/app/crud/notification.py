import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.notification import (
    ChannelType,
    DeliveryStatus,
    Notification,
    NotificationCreate,
    NotificationDelivery,
    NotificationStatus,
    NotificationUpdate,
)


def create_notification(
    *, session: Session, user_id: uuid.UUID, notification_in: NotificationCreate
) -> Notification:
    notification = Notification(
        user_id=user_id,
        title=notification_in.title,
        content=notification_in.content,
        channel=notification_in.channel,
        recipient=notification_in.recipient,
        scheduled_at=notification_in.scheduled_at,
        status=NotificationStatus.pending,
    )
    session.add(notification)
    session.commit()
    session.refresh(notification)
    return notification


def get_notification(
    *, session: Session, notification_id: uuid.UUID, user_id: uuid.UUID
) -> Notification | None:
    return session.scalars(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
    ).first()


def list_notifications(
    *,
    session: Session,
    user_id: uuid.UUID,
    skip: int = 0,
    limit: int = 100,
    status: NotificationStatus | None = None,
) -> tuple[list[Notification], int]:
    filters = [Notification.user_id == user_id]
    if status is not None:
        filters.append(Notification.status == status)

    count = (
        session.scalar(
            select(func.count()).select_from(Notification).where(*filters)
        )
        or 0
    )
    notifications = session.scalars(
        select(Notification)
        .options(joinedload(Notification.deliveries))
        .where(*filters)
        .order_by(Notification.created_at.desc())
        .offset(skip)
        .limit(limit)
    ).unique().all()
    return list(notifications), count


def list_due_notifications(
    *,
    session: Session,
    user_id: uuid.UUID,
    now: datetime | None = None,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[Notification], int]:
    if now is None:
        now = datetime.now(timezone.utc)

    filters = [
        Notification.user_id == user_id,
        Notification.status == NotificationStatus.pending,
        Notification.scheduled_at.isnot(None),
        Notification.scheduled_at <= now,
    ]
    count = (
        session.scalar(
            select(func.count()).select_from(Notification).where(*filters)
        )
        or 0
    )
    notifications = session.scalars(
        select(Notification)
        .options(joinedload(Notification.deliveries))
        .where(*filters)
        .order_by(Notification.scheduled_at.asc())
        .offset(skip)
        .limit(limit)
    ).unique().all()
    return list(notifications), count


def update_notification(
    *,
    session: Session,
    db_notification: Notification,
    notification_in: NotificationUpdate,
) -> Notification:
    update_data = notification_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(db_notification, field, value)
    session.add(db_notification)
    session.commit()
    session.refresh(db_notification)
    return db_notification


def set_notification_status(
    *,
    session: Session,
    db_notification: Notification,
    status: NotificationStatus,
) -> Notification:
    db_notification.status = status
    session.add(db_notification)
    session.commit()
    session.refresh(db_notification)
    return db_notification


def delete_notification(*, session: Session, db_notification: Notification) -> None:
    session.delete(db_notification)
    session.commit()


def list_channel_delivery_history(
    *,
    session: Session,
    user_id: uuid.UUID,
    channel: ChannelType,
    window_minutes: int | None = None,
    limit: int = 20,
) -> list[NotificationDelivery]:
    stmt = (
        select(NotificationDelivery)
        .join(Notification, NotificationDelivery.notification_id == Notification.id)
        .where(
            Notification.user_id == user_id,
            NotificationDelivery.channel == channel,
        )
        .order_by(NotificationDelivery.sent_at.desc())
        .limit(limit)
    )
    if window_minutes is not None:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=window_minutes)
        stmt = stmt.where(NotificationDelivery.sent_at >= cutoff)
    return list(session.scalars(stmt).all())


def create_delivery_log(
    *,
    session: Session,
    notification_id: uuid.UUID,
    channel: ChannelType,
    status: DeliveryStatus,
    details: dict[str, Any],
) -> NotificationDelivery:
    delivery = NotificationDelivery(
        notification_id=notification_id,
        channel=channel,
        status=status,
        details=details,
    )
    session.add(delivery)
    session.commit()
    session.refresh(delivery)
    return delivery
