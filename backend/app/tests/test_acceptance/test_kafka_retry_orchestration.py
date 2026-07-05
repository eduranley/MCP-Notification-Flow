"""Acceptance tests for Phase 4 — Kafka retry / DLQ orchestration."""

import asyncio

import pytest

from app.core.config import settings
from app.models import ChannelType
from app.services.kafka import get_messaging
from app.services.kafka.consumer import publish_notification_retry
from tests.test_kafka.test_kafka_e2e import (
    _create_notification_kafka,
    _dispatch_notification_kafka,
    _poll_notification_status,
)


@pytest.mark.asyncio
async def test_phase4_manual_dispatch_publishes_retry_topic(
    kafka_authenticated_client, db_session, kafka_test_user
):
    from app import crud
    from app.models import NotificationCreate
    from app.models.notification import NotificationStatus

    client, headers = kafka_authenticated_client
    notification = crud.create_notification(
        session=db_session,
        user_id=kafka_test_user.id,
        notification_in=NotificationCreate(
            channel=ChannelType.email,
            title="Manual retry",
            content="Dispatch via retry topic",
            recipient="user@example.com",
        ),
    )
    notification.status = NotificationStatus.failed
    db_session.add(notification)
    db_session.commit()

    response = _dispatch_notification_kafka(client, headers, notification.id)
    assert response.status_code == 202

    messaging = get_messaging()
    assert messaging.published_created == []
    assert len(messaging.published_retry) == 1
    assert messaging.published_retry[0].attempt == 0


@pytest.mark.asyncio
async def test_phase4_retry_event_reprocesses_failed_notification(
    kafka_authenticated_client, kafka_worker_runner, db_session, kafka_test_user
):
    from app import crud
    from app.models import NotificationCreate
    from app.models.notification import NotificationStatus

    notification = crud.create_notification(
        session=db_session,
        user_id=kafka_test_user.id,
        notification_in=NotificationCreate(
            channel=ChannelType.email,
            title="Kafka retry",
            content="Worker retry path",
            recipient="user@example.com",
        ),
    )
    notification.status = NotificationStatus.failed
    db_session.add(notification)
    db_session.commit()

    await publish_notification_retry(
        notification_id=notification.id,
        user_id=kafka_test_user.id,
        attempt=1,
    )
    await asyncio.sleep(0.1)

    client, headers = kafka_authenticated_client
    data = await _poll_notification_status(
        client,
        str(notification.id),
        expected="sent",
        db_session=db_session,
    )
    assert data["latest_delivery"]["status"] == "success"


@pytest.mark.asyncio
async def test_phase4_failed_sms_includes_attempt_for_n8n(
    kafka_authenticated_client, kafka_worker_runner, db_session
):
    client, headers = kafka_authenticated_client
    response = _create_notification_kafka(
        client,
        headers,
        {
            "channel": ChannelType.sms.value,
            "title": "SMS fail",
            "content": "x" * 161,
            "recipient": "+5491112345678",
        },
    )
    assert response.status_code == 202
    notification_id = response.json()["id"]

    await _poll_notification_status(
        client, notification_id, expected="failed", db_session=db_session
    )

    messaging = get_messaging()
    assert len(messaging.published_failed) == 1
    assert messaging.published_failed[0].attempt == 1
    assert "160" in messaging.published_failed[0].error
