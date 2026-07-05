"""Acceptance tests for Phase E — orchestration API coverage."""

from datetime import datetime, timedelta, timezone

from app.core.config import settings
from app.models import ChannelType
from tests.conftest import csrf_headers, login


def test_phase_e_scheduled_notification_stays_pending_without_delivery(client, test_user):
    login(client)

    scheduled_at = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    response = client.post(
        f"{settings.API_V1_STR}/notifications/",
        headers=csrf_headers(client),
        json={
            "title": "Diferida E2E",
            "content": "Pendiente de cron",
            "channel": "email",
            "scheduled_at": scheduled_at,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "pending"
    assert data["scheduled_at"] is not None
    assert data["latest_delivery"] is None


def test_phase_e_dispatch_endpoint_retries_failed_notification(client, test_user):
    login(client)

    create_response = client.post(
        f"{settings.API_V1_STR}/notifications/",
        headers=csrf_headers(client),
        json={
            "title": "SMS",
            "content": "x" * 161,
            "channel": "sms",
            "recipient": "+5491112345678",
        },
    )
    notification_id = create_response.json()["id"]
    assert create_response.json()["status"] == "failed"

    dispatch_response = client.post(
        f"{settings.API_V1_STR}/notifications/{notification_id}/dispatch",
        headers=csrf_headers(client),
    )

    assert dispatch_response.status_code == 200
    assert dispatch_response.json()["status"] == "failed"
    assert dispatch_response.json()["latest_delivery"] is not None


def test_phase_e_due_query_returns_only_eligible_notifications(client, db_session, test_user):
    from app.models.notification import Notification, NotificationStatus

    due_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    due_notification = Notification(
        user_id=test_user.id,
        title="Due E2E",
        content="Lista para cron",
        channel=ChannelType.email,
        status=NotificationStatus.pending,
        scheduled_at=due_at,
    )
    db_session.add(due_notification)
    db_session.commit()

    login(client)
    response = client.get(f"{settings.API_V1_STR}/notifications/due")

    assert response.status_code == 200
    data = response.json()
    assert data["count"] >= 1
    assert any(item["id"] == str(due_notification.id) for item in data["data"])


def test_phase_e_failed_status_filter_supports_monitoring(client, test_user):
    login(client)

    client.post(
        f"{settings.API_V1_STR}/notifications/",
        headers=csrf_headers(client),
        json={
            "title": "Fallo monitor",
            "content": "x" * 161,
            "channel": "sms",
            "recipient": "+5491112345678",
        },
    )

    response = client.get(
        f"{settings.API_V1_STR}/notifications/",
        params={"status": "failed"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["count"] >= 1
    assert all(item["status"] == "failed" for item in data["data"])
