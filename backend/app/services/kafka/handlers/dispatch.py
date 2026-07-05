import logging

from app import crud
from app.core.config import settings
from app.core.db import SessionLocal
from app.models.notification import DeliveryStatus, NotificationStatus
from app.services.graph.notification_graph import dispatch_notification
from app.services.kafka.consumer import (
    publish_notification_dlq,
    publish_notification_failed,
    publish_notification_sent,
)
from app.services.kafka.schemas import DispatchInbound, NotificationCreatedEvent
from app.services.notification_dispatch import should_defer_dispatch

logger = logging.getLogger(__name__)


def _failed_attempt_for(event: DispatchInbound) -> int:
    if event.source == "created":
        return 1
    return event.attempt + 1


async def handle_dispatch_event(event: DispatchInbound) -> None:
    if (
        event.source == "retry"
        and event.attempt >= settings.KAFKA_MAX_DISPATCH_RETRIES
    ):
        error = event.previous_error or "max dispatch retries exceeded"
        await publish_notification_dlq(
            notification_id=event.notification_id,
            user_id=event.user_id,
            error=error,
            attempt=event.attempt,
        )
        logger.warning(
            "Routing notification_id=%s to DLQ after attempt=%s",
            event.notification_id,
            event.attempt,
        )
        return

    session = SessionLocal()
    try:
        notification = crud.get_notification(
            session=session,
            notification_id=event.notification_id,
            user_id=event.user_id,
        )
        user = crud.get_user_by_id(session=session, user_id=event.user_id)

        if notification is None or user is None:
            logger.warning(
                "Skipping orphan notification.%s notification_id=%s user_id=%s",
                event.source,
                event.notification_id,
                event.user_id,
            )
            return

        if notification.status == NotificationStatus.sent:
            logger.info(
                "Skipping already-sent notification_id=%s",
                event.notification_id,
            )
            return

        if should_defer_dispatch(notification):
            logger.info(
                "Skipping not-yet-due notification_id=%s scheduled_at=%s",
                event.notification_id,
                notification.scheduled_at,
            )
            return

        delivery = await dispatch_notification(
            session=session,
            notification=notification,
            user=user,
        )
        session.refresh(notification)

        if delivery.status == DeliveryStatus.success:
            await publish_notification_sent(
                notification_id=notification.id,
                user_id=user.id,
                channel=notification.channel.value,
                delivery_id=delivery.id,
                sent_at=delivery.sent_at,
            )
            logger.info(
                "Dispatched notification_id=%s channel=%s delivery_id=%s",
                notification.id,
                notification.channel.value,
                delivery.id,
            )
            return

        error = delivery.details.get("error", "dispatch failed")
        await publish_notification_failed(
            notification_id=notification.id,
            user_id=user.id,
            error=str(error),
            attempt=_failed_attempt_for(event),
        )
        logger.warning(
            "Dispatch failed notification_id=%s error=%s attempt=%s",
            notification.id,
            error,
            _failed_attempt_for(event),
        )
    finally:
        session.close()


async def handle_notification_created(event: NotificationCreatedEvent) -> None:
    await handle_dispatch_event(
        DispatchInbound(
            notification_id=event.notification_id,
            user_id=event.user_id,
            attempt=0,
            source="created",
        )
    )
