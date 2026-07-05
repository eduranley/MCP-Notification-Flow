"""Acceptance tests for Phase 2 — Kafka worker + LangGraph orchestration."""

from datetime import datetime, timedelta, timezone

import pytest

from app.core.config import settings
from app.models import ChannelType
from app.services.kafka import get_messaging
from tests.test_kafka.test_kafka_e2e import (
    _create_notification_kafka,
    _poll_notification_status,
)


@pytest.mark.asyncio
async def test_phase2_scheduled_notification_not_published_to_kafka(
    kafka_authenticated_client,
):
    client, headers = kafka_authenticated_client
    scheduled_at = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    response = _create_notification_kafka(
        client,
        headers,
        {
            "channel": ChannelType.email.value,
            "title": "Scheduled Kafka",
            "content": "Should not enqueue",
            "recipient": "user@example.com",
            "scheduled_at": scheduled_at,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "pending"
    assert data["latest_delivery"] is None
    assert get_messaging().published_created == []


@pytest.mark.asyncio
async def test_phase2_kafka_pipeline_delivers_email(
    kafka_authenticated_client, kafka_worker_runner, db_session
):
    client, headers = kafka_authenticated_client
    response = _create_notification_kafka(
        client,
        headers,
        {
            "channel": ChannelType.email.value,
            "title": "Phase 2 acceptance",
            "content": "Worker + LangGraph",
        },
    )
    assert response.status_code == 202
    notification_id = response.json()["id"]

    data = await _poll_notification_status(
        client, notification_id, expected="sent", db_session=db_session
    )
    assert data["latest_delivery"]["status"] == "success"
    assert "template_preview" in data["latest_delivery"]["details"]
