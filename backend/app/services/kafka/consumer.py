import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import datetime

from app.services.kafka.backend import get_messaging
from app.services.kafka.schemas import (
    ConsumedEvent,
    DispatchInbound,
    NotificationCreatedEvent,
    NotificationDlqEvent,
    NotificationFailedEvent,
    NotificationRetryEvent,
    NotificationSentEvent,
)

logger = logging.getLogger(__name__)


async def init_messaging() -> None:
    from app.services.kafka.topics import ensure_kafka_topics

    await ensure_kafka_topics()
    await get_messaging().start()


async def shutdown_messaging() -> None:
    await get_messaging().stop()


async def publish_notification_created(
    *,
    notification_id: uuid.UUID,
    user_id: uuid.UUID,
    correlation_id: uuid.UUID | None = None,
) -> NotificationCreatedEvent:
    event = NotificationCreatedEvent(
        notification_id=notification_id,
        user_id=user_id,
        correlation_id=correlation_id,
    )
    await get_messaging().publish_created(event)
    return event


async def publish_notification_retry(
    *,
    notification_id: uuid.UUID,
    user_id: uuid.UUID,
    attempt: int = 0,
    previous_error: str | None = None,
    correlation_id: uuid.UUID | None = None,
) -> NotificationRetryEvent:
    event = NotificationRetryEvent(
        notification_id=notification_id,
        user_id=user_id,
        attempt=attempt,
        previous_error=previous_error,
        correlation_id=correlation_id,
    )
    await get_messaging().publish_retry(event)
    return event


async def publish_notification_sent(
    *,
    notification_id: uuid.UUID,
    user_id: uuid.UUID,
    channel: str,
    delivery_id: uuid.UUID,
    sent_at: datetime | None = None,
) -> NotificationSentEvent:
    event = NotificationSentEvent(
        notification_id=notification_id,
        user_id=user_id,
        channel=channel,
        delivery_id=delivery_id,
    )
    if sent_at is not None:
        event = event.model_copy(update={"sent_at": sent_at})
    await get_messaging().publish_sent(event)
    return event


async def publish_notification_failed(
    *,
    notification_id: uuid.UUID,
    user_id: uuid.UUID,
    error: str,
    attempt: int = 1,
) -> NotificationFailedEvent:
    event = NotificationFailedEvent(
        notification_id=notification_id,
        user_id=user_id,
        error=error,
        attempt=attempt,
    )
    await get_messaging().publish_failed(event)
    return event


async def publish_notification_dlq(
    *,
    notification_id: uuid.UUID,
    user_id: uuid.UUID,
    error: str,
    attempt: int,
) -> NotificationDlqEvent:
    event = NotificationDlqEvent(
        notification_id=notification_id,
        user_id=user_id,
        error=error,
        attempt=attempt,
    )
    await get_messaging().publish_dlq(event)
    return event


async def consume_created_events() -> AsyncIterator[ConsumedEvent[NotificationCreatedEvent]]:
    """Backward-compatible helper for tests that only publish created events."""
    messaging = get_messaging()
    async for consumed in messaging.consume_dispatch():
        if consumed.event.source != "created":
            continue
        created = NotificationCreatedEvent(
            notification_id=consumed.event.notification_id,
            user_id=consumed.event.user_id,
        )

        async def commit(done: ConsumedEvent = consumed) -> None:
            await done.commit()

        logger.info(
            "Consumed notification.created notification_id=%s",
            created.notification_id,
        )
        yield ConsumedEvent(event=created, commit=commit)


async def consume_dispatch_events() -> AsyncIterator[ConsumedEvent[DispatchInbound]]:
    messaging = get_messaging()
    async for consumed in messaging.consume_dispatch():
        logger.info(
            "Consumed notification.%s notification_id=%s attempt=%s",
            consumed.event.source,
            consumed.event.notification_id,
            consumed.event.attempt,
        )
        yield consumed


async def consume_failed_events() -> AsyncIterator[ConsumedEvent[NotificationFailedEvent]]:
    messaging = get_messaging()
    async for consumed in messaging.consume_failed():
        logger.info(
            "Consumed notification.failed notification_id=%s attempt=%s",
            consumed.event.notification_id,
            consumed.event.attempt,
        )
        yield consumed


async def run_consumer_loop(
    handler: Callable[[NotificationCreatedEvent], Awaitable[None]],
) -> None:
    """Backward-compatible consumer loop for created events only."""

    async for consumed in consume_dispatch_events():
        try:
            if consumed.event.source == "created":
                await handler(
                    NotificationCreatedEvent(
                        notification_id=consumed.event.notification_id,
                        user_id=consumed.event.user_id,
                    )
                )
            await consumed.commit()
        except Exception:
            logger.exception(
                "Failed to process notification.%s notification_id=%s",
                consumed.event.source,
                consumed.event.notification_id,
            )
            raise


async def run_dispatch_consumer_loop(
    handler: Callable[[DispatchInbound], Awaitable[None]],
) -> None:
    """Process created and retry events until the messaging backend stops."""
    async for consumed in consume_dispatch_events():
        try:
            await handler(consumed.event)
            await consumed.commit()
        except Exception:
            logger.exception(
                "Failed to process notification.%s notification_id=%s",
                consumed.event.source,
                consumed.event.notification_id,
            )
            raise
