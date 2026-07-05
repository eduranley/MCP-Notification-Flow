from datetime import datetime, timedelta, timezone

from app.core.config import settings
from app.models import ChannelType
from app.services.kafka import get_messaging
from tests.conftest import csrf_headers, login
from tests.test_notifications import _create_notification, _dispatch_notification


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


def test_create_notification_sync_returns_sent_when_kafka_disabled(
    client, test_user
):
    login(client)
    response = _create_notification(
        client,
        {
            "channel": ChannelType.email.value,
            "title": "Sync dispatch",
            "content": "Processed inline without Kafka",
            "recipient": "user@example.com",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "sent"
    assert data["latest_delivery"] is not None
    assert data["latest_delivery"]["status"] == "success"


def test_create_notification_returns_202_when_kafka_enabled(
    kafka_authenticated_client,
):
    client, headers = kafka_authenticated_client
    response = _create_notification_kafka(
        client,
        headers,
        {
            "channel": ChannelType.email.value,
            "title": "Kafka async",
            "content": "Queued for worker dispatch",
            "recipient": "user@example.com",
        },
    )
    assert response.status_code == 202
    data = response.json()
    assert data["status"] == "pending"
    assert data["latest_delivery"] is None
    assert response.headers["location"] == (
        f"{settings.API_V1_STR}/notifications/{data['id']}"
    )

    messaging = get_messaging()
    assert len(messaging.published_created) == 1
    assert str(messaging.published_created[0].notification_id) == data["id"]


def test_create_scheduled_notification_stays_pending_without_kafka_publish(
    kafka_authenticated_client,
):
    client, headers = kafka_authenticated_client
    scheduled_at = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    response = _create_notification_kafka(
        client,
        headers,
        {
            "channel": ChannelType.email.value,
            "title": "Scheduled",
            "content": "Future delivery",
            "recipient": "user@example.com",
            "scheduled_at": scheduled_at,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "pending"
    assert get_messaging().published_created == []


def test_dispatch_notification_returns_202_when_kafka_enabled(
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
            title="Pending dispatch",
            content="Worker should pick this up",
            recipient="user@example.com",
        ),
    )
    notification.status = NotificationStatus.failed
    db_session.add(notification)
    db_session.commit()

    response = _dispatch_notification_kafka(client, headers, notification.id)
    assert response.status_code == 202
    data = response.json()
    assert data["status"] == "failed"
    assert response.headers["location"] == (
        f"{settings.API_V1_STR}/notifications/{notification.id}"
    )

    messaging = get_messaging()
    assert len(messaging.published_retry) == 1
    assert messaging.published_retry[0].notification_id == notification.id
    assert messaging.published_retry[0].attempt == 0


def test_dispatch_sync_returns_sent_when_kafka_disabled(client, test_user):
    login(client)
    create_response = _create_notification(
        client,
        {
            "channel": ChannelType.sms.value,
            "title": "SMS fail",
            "content": "x" * 161,
            "recipient": "+5491112345678",
        },
    )
    notification_id = create_response.json()["id"]

    dispatch_response = _dispatch_notification(client, notification_id)
    assert dispatch_response.status_code == 200
    data = dispatch_response.json()
    assert data["status"] == "failed"
    assert data["latest_delivery"]["status"] == "failed"
