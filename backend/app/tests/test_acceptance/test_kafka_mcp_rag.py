"""Acceptance tests for Phase 3 — MCP + RAG through the Kafka worker pipeline."""

import importlib

import pytest

from app.core.config import settings
from app.models import ChannelType, DeliveryStatus, NotificationCreate
from app.services.mcp.client import InProcessMCPClient
from app.services.rag.types import EnrichedContent
from app import crud
from tests.test_kafka.test_kafka_e2e import (
    _create_notification_kafka,
    _poll_notification_status,
)

rag_enrich_content_module = importlib.import_module(
    "app.services.graph.nodes.rag_enrich_content"
)


@pytest.mark.asyncio
async def test_phase3_kafka_generic_notification_runs_rag_enrich(
    kafka_authenticated_client, kafka_worker_runner, db_session, monkeypatch
):
    async def fake_enrich(session, notification, *, mcp_client, **kwargs):
        return (
            EnrichedContent(
                title="Recordatorio personalizado",
                content="Hola, tu cita es mañana a las 10:00.",
                source="rag",
            ),
            "rag_enrich",
        )

    monkeypatch.setattr(
        rag_enrich_content_module, "enrich_notification_content", fake_enrich
    )

    client, headers = kafka_authenticated_client
    response = _create_notification_kafka(
        client,
        headers,
        {
            "channel": ChannelType.email.value,
            "title": "Hola",
            "content": "Mensaje genérico",
            "recipient": "user@example.com",
        },
    )
    assert response.status_code == 202
    notification_id = response.json()["id"]

    data = await _poll_notification_status(
        client, notification_id, expected="sent", db_session=db_session
    )
    details = data["latest_delivery"]["details"]
    assert "rag_enrich" in details["steps"]
    assert details["rag_source"] == "notification_embeddings"


@pytest.mark.asyncio
async def test_phase3_kafka_rate_limit_blocks_via_mcp_history(
    kafka_authenticated_client,
    kafka_worker_runner,
    db_session,
    kafka_test_user,
    monkeypatch,
):
    monkeypatch.setattr(settings, "RATE_LIMIT_MAX_RETRIES", 2)
    monkeypatch.setattr(settings, "RATE_LIMIT_WINDOW_MINUTES", 60)

    mcp_client = InProcessMCPClient(db_session)
    for _ in range(2):
        notification = crud.create_notification(
            session=db_session,
            user_id=kafka_test_user.id,
            notification_in=NotificationCreate(
                title="Fallo",
                content="Intento fallido",
                channel=ChannelType.email,
            ),
        )
        await mcp_client.log_notification(
            notification_id=notification.id,
            channel=ChannelType.email,
            status=DeliveryStatus.failed,
            details={"error": "simulated failure"},
        )

    client, headers = kafka_authenticated_client
    response = _create_notification_kafka(
        client,
        headers,
        {
            "channel": ChannelType.email.value,
            "title": "Nuevo intento",
            "content": "Debería bloquearse por rate limit",
            "recipient": "user@example.com",
        },
    )
    assert response.status_code == 202
    notification_id = response.json()["id"]

    data = await _poll_notification_status(
        client, notification_id, expected="failed", db_session=db_session
    )
    details = data["latest_delivery"]["details"]
    assert details["error"] == "max_retries_exceeded"
    assert details["steps"] == ["route_channel"]
