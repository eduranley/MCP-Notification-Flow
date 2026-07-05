import uuid
from datetime import datetime, timezone

import pytest

from app.core.config import settings
from app.models import ChannelType, DeliveryStatus, NotificationCreate
from app.services.graph.nodes.route_channel import route_channel
from app.services.graph.rate_limit import exceeds_retry_limit
from app.services.mcp.client import InProcessMCPClient
from app.services.mcp.schemas import ChannelLogEntry
from app import crud


def test_exceeds_retry_limit_counts_failed_entries():
    history = [
        ChannelLogEntry(
            delivery_id=uuid.uuid4(),
            notification_id=uuid.uuid4(),
            channel=ChannelType.email,
            status=DeliveryStatus.failed,
            details={},
            sent_at=datetime.now(timezone.utc),
        )
        for _ in range(settings.RATE_LIMIT_MAX_RETRIES)
    ]

    assert exceeds_retry_limit(history) is True


@pytest.mark.asyncio
async def test_route_channel_blocks_when_max_retries_exceeded(
    db_session, test_user, monkeypatch
):
    monkeypatch.setattr(settings, "RATE_LIMIT_MAX_RETRIES", 2)

    mcp_client = InProcessMCPClient(db_session)
    for _ in range(2):
        notification = crud.create_notification(
            session=db_session,
            user_id=test_user.id,
            notification_in=NotificationCreate(
                title="Fallo",
                content="Error previo",
                channel=ChannelType.email,
            ),
        )
        await mcp_client.log_notification(
            notification_id=notification.id,
            channel=ChannelType.email,
            status=DeliveryStatus.failed,
            details={"error": "failed"},
        )

    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Nuevo",
            content="Otro intento",
            channel=ChannelType.email,
        ),
    )

    result = await route_channel(
        {
            "session": db_session,
            "notification": notification,
            "user": test_user,
        }
    )

    assert result["routing_error"] == "max_retries_exceeded"
