import uuid

import pytest

from app.core.config import settings
from app.services.kafka import get_messaging


def test_internal_enqueue_retry(kafka_client, monkeypatch):
    monkeypatch.setattr(settings, "KAFKA_INTERNAL_API_KEY", "")
    notification_id = uuid.uuid4()
    user_id = uuid.uuid4()

    response = kafka_client.post(
        f"{settings.API_V1_STR}/internal/kafka/retry",
        json={
            "notification_id": str(notification_id),
            "user_id": str(user_id),
            "attempt": 2,
            "previous_error": "timeout",
        },
    )

    assert response.status_code == 202
    data = response.json()
    assert data["status"] == "queued"
    assert data["topic"] == settings.KAFKA_TOPIC_RETRY

    messaging = get_messaging()
    assert len(messaging.published_retry) == 1
    assert messaging.published_retry[0].attempt == 2
    assert messaging.published_retry[0].previous_error == "timeout"


def test_internal_enqueue_dlq(kafka_client, monkeypatch):
    monkeypatch.setattr(settings, "KAFKA_INTERNAL_API_KEY", "")
    notification_id = uuid.uuid4()
    user_id = uuid.uuid4()

    response = kafka_client.post(
        f"{settings.API_V1_STR}/internal/kafka/dlq",
        json={
            "notification_id": str(notification_id),
            "user_id": str(user_id),
            "error": "max_retries_exceeded",
            "attempt": 3,
        },
    )

    assert response.status_code == 202
    data = response.json()
    assert data["status"] == "dlq"
    assert data["topic"] == settings.KAFKA_TOPIC_DLQ

    messaging = get_messaging()
    assert len(messaging.published_dlq) == 1
    assert messaging.published_dlq[0].error == "max_retries_exceeded"


def test_internal_api_key_required_when_configured(kafka_client, monkeypatch):
    monkeypatch.setattr(settings, "KAFKA_INTERNAL_API_KEY", "secret-bridge-key")

    response = kafka_client.post(
        f"{settings.API_V1_STR}/internal/kafka/retry",
        json={
            "notification_id": str(uuid.uuid4()),
            "user_id": str(uuid.uuid4()),
            "attempt": 1,
        },
    )
    assert response.status_code == 403

    authorized = kafka_client.post(
        f"{settings.API_V1_STR}/internal/kafka/retry",
        headers={"X-Internal-Api-Key": "secret-bridge-key"},
        json={
            "notification_id": str(uuid.uuid4()),
            "user_id": str(uuid.uuid4()),
            "attempt": 1,
        },
    )
    assert authorized.status_code == 202
