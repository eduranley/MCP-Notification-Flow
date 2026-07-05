import asyncio

from sqlalchemy.orm import Session

from app.models.notification import Notification, NotificationDelivery
from app.models.user import User
from app.services.graph.notification_graph import dispatch_notification
from app.services.graph.routing import resolve_recipient

__all__ = ["resolve_recipient", "send_notification", "send_notification_async"]


async def send_notification_async(
    *, session: Session, notification: Notification, user: User
) -> NotificationDelivery:
    return await dispatch_notification(
        session=session,
        notification=notification,
        user=user,
    )


def send_notification(
    *, session: Session, notification: Notification, user: User
) -> NotificationDelivery:
    return asyncio.run(
        send_notification_async(
            session=session,
            notification=notification,
            user=user,
        )
    )
