import asyncio
import uuid

import pytest

from app import crud
from app.core.config import settings
from app.models import ChannelType, NotificationCreate
from app.models.notification import NotificationStatus
from app.services.kafka.backend import InMemoryKafkaMessaging, reset_messaging, set_messaging
from app.services.kafka.consumer import (
    publish_notification_dlq,
    publish_notification_retry,
    run_dispatch_consumer_loop,
)
from app.services.kafka.handlers.dispatch import handle_dispatch_event


@pytest.mark.asyncio
async def test_publish_retry_and_consume(
    patched_worker_session, db_session, kafka_test_user, started_messaging
):
    notification = crud.create_notification(
        session=db_session,
        user_id=kafka_test_user.id,
        notification_in=NotificationCreate(
            title="Retry me",
            content="Second attempt",
            channel=ChannelType.email,
        ),
    )
    notification.status = NotificationStatus.failed
    db_session.add(notification)
    db_session.commit()

    consumed = []

    async def track(event):
        consumed.append(event)

    consumer_task = asyncio.create_task(run_dispatch_consumer_loop(track))
    await publish_notification_retry(
        notification_id=notification.id,
        user_id=kafka_test_user.id,
        attempt=1,
        previous_error="first failure",
    )

    await asyncio.sleep(0.1)
    await started_messaging.stop()
    await asyncio.wait_for(consumer_task, timeout=2)

    assert len(consumed) == 1
    assert consumed[0].source == "retry"
    assert consumed[0].attempt == 1
    assert len(started_messaging.published_retry) == 1


@pytest.mark.asyncio
async def test_worker_retry_dispatches_failed_notification_to_sent(
    patched_worker_session, db_session, kafka_test_user
):
    backend = InMemoryKafkaMessaging()
    set_messaging(backend)
    await backend.start()

    notification = crud.create_notification(
        session=db_session,
        user_id=kafka_test_user.id,
        notification_in=NotificationCreate(
            title="Retry success",
            content="Should send on retry",
            channel=ChannelType.email,
        ),
    )
    notification.status = NotificationStatus.failed
    db_session.add(notification)
    db_session.commit()

    consumer_task = asyncio.create_task(
        run_dispatch_consumer_loop(handle_dispatch_event)
    )
    await publish_notification_retry(
        notification_id=notification.id,
        user_id=kafka_test_user.id,
        attempt=0,
    )

    await asyncio.sleep(0.1)
    await backend.stop()
    await asyncio.wait_for(consumer_task, timeout=2)

    db_session.refresh(notification)
    assert notification.status == NotificationStatus.sent
    assert len(backend.published_sent) == 1
    reset_messaging()


@pytest.mark.asyncio
async def test_worker_retry_at_max_attempt_routes_to_dlq(
    patched_worker_session, db_session, kafka_test_user, monkeypatch
):
    monkeypatch.setattr(settings, "KAFKA_MAX_DISPATCH_RETRIES", 3)

    backend = InMemoryKafkaMessaging()
    set_messaging(backend)
    await backend.start()

    notification = crud.create_notification(
        session=db_session,
        user_id=kafka_test_user.id,
        notification_in=NotificationCreate(
            title="DLQ",
            content="No more retries",
            channel=ChannelType.email,
        ),
    )

    consumer_task = asyncio.create_task(
        run_dispatch_consumer_loop(handle_dispatch_event)
    )
    await publish_notification_retry(
        notification_id=notification.id,
        user_id=kafka_test_user.id,
        attempt=3,
        previous_error="max retries",
    )

    await asyncio.sleep(0.05)
    await backend.stop()
    await asyncio.wait_for(consumer_task, timeout=2)

    assert len(backend.published_dlq) == 1
    assert backend.published_dlq[0].notification_id == notification.id
    assert backend.published_dlq[0].attempt == 3
    reset_messaging()


@pytest.mark.asyncio
async def test_publish_dlq_helper(started_messaging):
    notification_id = uuid.uuid4()
    user_id = uuid.uuid4()
    event = await publish_notification_dlq(
        notification_id=notification_id,
        user_id=user_id,
        error="permanent failure",
        attempt=3,
    )
    assert event.notification_id == notification_id
    assert started_messaging.published_dlq == [event]
