import asyncio
import uuid

import pytest

from app.services.kafka.consumer import publish_notification_created
from app.services.kafka.backend import NullKafkaMessaging
from app.services.kafka.schemas import NotificationCreatedEvent


async def _consume_one(backend):
    async for consumed in backend.consume_dispatch():
        await consumed.commit()
        return consumed.event
    raise AssertionError("No event consumed")


@pytest.mark.asyncio
async def test_in_memory_publish_and_consume(started_messaging):
    notification_id = uuid.uuid4()
    user_id = uuid.uuid4()
    event = NotificationCreatedEvent(
        notification_id=notification_id,
        user_id=user_id,
    )

    consumer_task = asyncio.create_task(_consume_one(started_messaging))
    await started_messaging.publish_created(event)

    consumed = await asyncio.wait_for(consumer_task, timeout=1)
    assert consumed.notification_id == notification_id
    assert consumed.user_id == user_id
    assert consumed.source == "created"
    assert started_messaging.published_created == [event]


@pytest.mark.asyncio
async def test_publish_notification_created_helper(started_messaging):
    notification_id = uuid.uuid4()
    user_id = uuid.uuid4()

    consumer_task = asyncio.create_task(_consume_one(started_messaging))
    published = await publish_notification_created(
        notification_id=notification_id,
        user_id=user_id,
    )

    consumed = await asyncio.wait_for(consumer_task, timeout=1)
    assert consumed.notification_id == published.notification_id
    assert consumed.user_id == published.user_id
    assert consumed.source == "created"


@pytest.mark.asyncio
async def test_null_messaging_is_noop():
    backend = NullKafkaMessaging()
    await backend.start()
    event = NotificationCreatedEvent(
        notification_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
    )
    await backend.publish_created(event)
    await backend.stop()

    messages = []
    async for consumed in backend.consume_dispatch():
        messages.append(consumed)
    assert messages == []
