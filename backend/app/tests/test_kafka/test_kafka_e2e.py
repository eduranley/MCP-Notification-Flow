import asyncio

import pytest

from app.core.config import settings
from app.models import ChannelType
from app.services.kafka import get_messaging


def _create_notification_kafka(client, headers, payload):
    return client.post(
        f"{settings.API_V1_STR}/notifications/",
        headers=headers,
        json=payload,
    )


def _dispatch_notification_kafka(client, headers, notification_id):
    return client.post(
        f"{settings.API_V1_STR}/notifications/{notification_id}/dispatch",
        headers=headers,
    )


async def _poll_notification_status(
    client,
    notification_id,
    *,
    expected: str,
    db_session=None,
    attempts: int = 40,
):
    for _ in range(attempts):
        await asyncio.sleep(0.05)
        if db_session is not None:
            db_session.expire_all()
        response = client.get(f"{settings.API_V1_STR}/notifications/{notification_id}")
        data = response.json()
        if data["status"] != expected:
            continue
        if expected == "sent" and data.get("latest_delivery") is None:
            continue
        if expected == "failed" and data.get("latest_delivery") is None:
            continue
        return data
    raise AssertionError(
        f"Notification {notification_id} did not reach status={expected}"
    )


async def _wait_for_kafka_outcome(*, sent: int = 0, failed: int = 0, attempts: int = 40):
    messaging = get_messaging()
    for _ in range(attempts):
        if len(messaging.published_sent) >= sent and len(messaging.published_failed) >= failed:
            return messaging
        await asyncio.sleep(0.05)
    raise AssertionError(
        f"Kafka outcome not reached: sent={len(messaging.published_sent)} "
        f"failed={len(messaging.published_failed)}"
    )


@pytest.mark.asyncio
async def test_e2e_kafka_create_polls_until_sent(
    kafka_authenticated_client, kafka_worker_runner, db_session
):
    client, headers = kafka_authenticated_client
    create_response = _create_notification_kafka(
        client,
        headers,
        {
            "channel": ChannelType.email.value,
            "title": "Kafka E2E",
            "content": "End-to-end async dispatch",
            "recipient": "user@example.com",
        },
    )
    assert create_response.status_code == 202
    notification_id = create_response.json()["id"]
    assert create_response.json()["status"] == "pending"

    data = await _poll_notification_status(
        client, notification_id, expected="sent", db_session=db_session
    )

    assert data["latest_delivery"]["status"] == "success"

    messaging = await _wait_for_kafka_outcome(sent=1)
    assert len(messaging.published_created) == 1
    assert messaging.published_failed == []


@pytest.mark.asyncio
async def test_e2e_kafka_dispatch_endpoint_polls_until_failed(
    kafka_authenticated_client, kafka_worker_runner, db_session, kafka_test_user
):
    from app import crud
    from app.models import NotificationCreate
    from app.models.notification import NotificationStatus

    client, headers = kafka_authenticated_client
    notification = crud.create_notification(
        session=db_session,
        user_id=kafka_test_user.id,
        notification_in=NotificationCreate(
            channel=ChannelType.sms,
            title="Retry me",
            content="x" * 161,
            recipient="+5491112345678",
        ),
    )
    notification.status = NotificationStatus.failed
    db_session.add(notification)
    db_session.commit()

    dispatch_response = _dispatch_notification_kafka(
        client, headers, notification.id
    )
    assert dispatch_response.status_code == 202

    data = await _poll_notification_status(
        client, str(notification.id), expected="failed", db_session=db_session
    )
    assert data["latest_delivery"]["status"] == "failed"

    messaging = await _wait_for_kafka_outcome(failed=1)
    assert len(messaging.published_retry) == 1
    assert len(messaging.published_failed) == 1
    assert "160" in messaging.published_failed[0].error
    assert messaging.published_failed[0].attempt == 1
