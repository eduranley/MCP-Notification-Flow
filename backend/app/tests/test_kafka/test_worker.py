import asyncio
import uuid

import pytest

from app import crud
from app.core.config import settings
from app.models import ChannelType, NotificationCreate
from app.models.notification import NotificationStatus
from app.services.kafka.backend import InMemoryKafkaMessaging, reset_messaging, set_messaging
from app.services.kafka.consumer import publish_notification_created, run_consumer_loop
from app.services.kafka.handlers.dispatch import handle_notification_created


@pytest.mark.asyncio
async def test_worker_handler_dispatches_email_to_sent(
    patched_worker_session, db_session, kafka_test_user
):
    backend = InMemoryKafkaMessaging()
    set_messaging(backend)
    await backend.start()

    notification = crud.create_notification(
        session=db_session,
        user_id=kafka_test_user.id,
        notification_in=NotificationCreate(
            title="Worker dispatch",
            content="Hello from Kafka worker",
            channel=ChannelType.email,
        ),
    )

    consumer_task = asyncio.create_task(
        run_consumer_loop(handle_notification_created)
    )
    await publish_notification_created(
        notification_id=notification.id,
        user_id=kafka_test_user.id,
    )

    await asyncio.sleep(0.1)
    await backend.stop()
    await asyncio.wait_for(consumer_task, timeout=2)

    db_session.refresh(notification)
    assert notification.status == NotificationStatus.sent
    assert len(backend.published_sent) == 1
    assert backend.published_sent[0].notification_id == notification.id
    assert backend.published_failed == []
    reset_messaging()


@pytest.mark.asyncio
async def test_worker_handler_publishes_failed_for_invalid_sms(
    patched_worker_session, db_session, kafka_test_user
):
    backend = InMemoryKafkaMessaging()
    set_messaging(backend)
    await backend.start()

    notification = crud.create_notification(
        session=db_session,
        user_id=kafka_test_user.id,
        notification_in=NotificationCreate(
            title="SMS fail",
            content="x" * 161,
            channel=ChannelType.sms,
            recipient="+5491112345678",
        ),
    )

    consumer_task = asyncio.create_task(
        run_consumer_loop(handle_notification_created)
    )
    await publish_notification_created(
        notification_id=notification.id,
        user_id=kafka_test_user.id,
    )

    await asyncio.sleep(0.1)
    await backend.stop()
    await asyncio.wait_for(consumer_task, timeout=2)

    db_session.refresh(notification)
    assert notification.status == NotificationStatus.failed
    assert backend.published_sent == []
    assert len(backend.published_failed) == 1
    assert "160" in backend.published_failed[0].error
    reset_messaging()


@pytest.mark.asyncio
async def test_worker_handler_skips_already_sent(
    patched_worker_session, db_session, kafka_test_user
):
    backend = InMemoryKafkaMessaging()
    set_messaging(backend)
    await backend.start()

    notification = crud.create_notification(
        session=db_session,
        user_id=kafka_test_user.id,
        notification_in=NotificationCreate(
            title="Already sent",
            content="Skip me",
            channel=ChannelType.email,
        ),
    )
    notification.status = NotificationStatus.sent
    db_session.add(notification)
    db_session.commit()

    consumer_task = asyncio.create_task(
        run_consumer_loop(handle_notification_created)
    )
    await publish_notification_created(
        notification_id=notification.id,
        user_id=kafka_test_user.id,
    )

    await asyncio.sleep(0.05)
    await backend.stop()
    await asyncio.wait_for(consumer_task, timeout=2)

    assert backend.published_sent == []
    assert backend.published_failed == []
    reset_messaging()


@pytest.mark.asyncio
async def test_run_consumer_loop_processes_and_commits_event():
    backend = InMemoryKafkaMessaging()
    set_messaging(backend)
    await backend.start()

    processed: list[uuid.UUID] = []

    async def track_handler(event):
        processed.append(event.notification_id)

    consumer_task = asyncio.create_task(run_consumer_loop(track_handler))

    notification_id = uuid.uuid4()
    user_id = uuid.uuid4()
    await publish_notification_created(
        notification_id=notification_id,
        user_id=user_id,
    )

    await asyncio.sleep(0.05)
    await backend.stop()
    await asyncio.wait_for(consumer_task, timeout=1)

    assert len(processed) == 1
    assert processed[0] == notification_id
    reset_messaging()


@pytest.mark.asyncio
async def test_worker_stops_gracefully_on_backend_shutdown():
    backend = InMemoryKafkaMessaging()
    set_messaging(backend)
    await backend.start()

    processed: list[uuid.UUID] = []

    async def track_ids(event) -> None:
        processed.append(event.notification_id)

    consumer_task = asyncio.create_task(run_consumer_loop(track_ids))

    notification_id = uuid.uuid4()
    await publish_notification_created(
        notification_id=notification_id,
        user_id=uuid.uuid4(),
    )

    await asyncio.sleep(0.05)
    await backend.stop()
    await asyncio.wait_for(consumer_task, timeout=1)

    assert processed == [notification_id]
    reset_messaging()


@pytest.mark.asyncio
async def test_run_worker_requires_kafka_enabled(monkeypatch):
    from app.worker import run_worker

    monkeypatch.setattr("app.worker.settings.KAFKA_ENABLED", False)
    monkeypatch.setattr("app.worker.settings.KAFKA_IN_MEMORY", False)

    with pytest.raises(RuntimeError, match="KAFKA_ENABLED"):
        await run_worker()
