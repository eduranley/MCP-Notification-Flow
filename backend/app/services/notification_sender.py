from sqlalchemy.orm import Session

from app import crud
from app.models.notification import (
    ChannelType,
    DeliveryStatus,
    Notification,
    NotificationDelivery,
    NotificationStatus,
)
from app.models.user import User
from app.services.channels import get_channel_sender


def resolve_recipient(*, notification: Notification, user: User) -> str:
    if notification.channel == ChannelType.email:
        return user.email
    return notification.recipient or ""


def send_notification(
    *, session: Session, notification: Notification, user: User
) -> NotificationDelivery:
    recipient = resolve_recipient(notification=notification, user=user)

    if notification.channel == ChannelType.email:
        notification.recipient = recipient
        session.add(notification)
        session.flush()

    sender = get_channel_sender(notification.channel)
    result = sender.send(notification=notification, recipient=recipient)

    if result.error:
        result.details["error"] = result.error

    delivery = crud.create_delivery_log(
        session=session,
        notification_id=notification.id,
        channel=notification.channel,
        status=result.status,
        details=result.details,
    )

    notification_status = (
        NotificationStatus.sent
        if result.status == DeliveryStatus.success
        else NotificationStatus.failed
    )
    crud.set_notification_status(
        session=session,
        db_notification=notification,
        status=notification_status,
    )

    return delivery
