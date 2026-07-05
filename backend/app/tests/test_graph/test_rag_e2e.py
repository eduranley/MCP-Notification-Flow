import importlib

import pytest

rag_enrich_content_module = importlib.import_module(
    "app.services.graph.nodes.rag_enrich_content"
)
from app.core.config import settings
from app.models import ChannelType, DeliveryStatus, NotificationCreate
from app.services.graph import dispatch_notification
from app.services.mcp.client import InProcessMCPClient
from app.services.rag.types import EnrichedContent
from app import crud


@pytest.mark.asyncio
async def test_graph_generic_notification_includes_rag_enrich_step(
    db_session, test_user, monkeypatch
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

    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Hola",
            content="Mensaje genérico",
            channel=ChannelType.email,
        ),
    )

    delivery = await dispatch_notification(
        session=db_session,
        notification=notification,
        user=test_user,
    )

    assert "rag_enrich" in delivery.details["steps"]
    assert delivery.details["rag_source"] == "notification_embeddings"
    assert delivery.status == DeliveryStatus.success


@pytest.mark.asyncio
async def test_graph_blocks_send_when_rate_limit_exceeded(
    db_session, test_user, monkeypatch
):
    monkeypatch.setattr(settings, "RATE_LIMIT_MAX_RETRIES", 2)
    monkeypatch.setattr(settings, "RATE_LIMIT_WINDOW_MINUTES", 60)

    mcp_client = InProcessMCPClient(db_session)

    for _ in range(2):
        notification = crud.create_notification(
            session=db_session,
            user_id=test_user.id,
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

    blocked = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Nuevo intento",
            content="Debería bloquearse por rate limit",
            channel=ChannelType.email,
        ),
    )

    delivery = await dispatch_notification(
        session=db_session,
        notification=blocked,
        user=test_user,
    )

    db_session.refresh(blocked)
    assert blocked.status.value == "failed"
    assert delivery.status == DeliveryStatus.failed
    assert delivery.details["error"] == "max_retries_exceeded"
    assert delivery.details["steps"] == ["route_channel"]
