from datetime import datetime, timedelta, timezone

from sqlalchemy import select

import pytest

from app import crud
from app.models import ChannelType, DeliveryStatus, NotificationCreate
from app.models.notification import NotificationDelivery


@pytest.mark.asyncio
async def test_get_channel_history_returns_recent_deliveries(
    db_session, mcp_client, test_user, sample_notification
):
    await mcp_client.log_notification(
        notification_id=sample_notification.id,
        channel=ChannelType.email,
        status=DeliveryStatus.success,
        details={"steps": ["register_send"]},
    )

    other = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="SMS",
            content="Short",
            channel=ChannelType.sms,
            recipient="+5491112345678",
        ),
    )
    await mcp_client.log_notification(
        notification_id=other.id,
        channel=ChannelType.sms,
        status=DeliveryStatus.failed,
        details={"error": "too long"},
    )

    history = await mcp_client.get_channel_history(test_user.id, ChannelType.email)

    assert len(history) == 1
    assert history[0].notification_id == sample_notification.id
    assert history[0].status == DeliveryStatus.success


@pytest.mark.asyncio
async def test_get_channel_history_respects_limit(db_session, mcp_client, test_user):
    for index in range(3):
        notification = crud.create_notification(
            session=db_session,
            user_id=test_user.id,
            notification_in=NotificationCreate(
                title=f"Push {index}",
                content="Alert",
                channel=ChannelType.push,
                recipient="a" * 16,
            ),
        )
        await mcp_client.log_notification(
            notification_id=notification.id,
            channel=ChannelType.push,
            status=DeliveryStatus.success,
            details={"steps": ["register_send"]},
        )

    history = await mcp_client.get_channel_history(
        test_user.id, ChannelType.push, limit=2
    )

    assert len(history) == 2


@pytest.mark.asyncio
async def test_get_channel_history_filters_by_window(
    db_session, mcp_client, test_user, sample_notification
):
    delivery = await mcp_client.log_notification(
        notification_id=sample_notification.id,
        channel=ChannelType.email,
        status=DeliveryStatus.success,
        details={"steps": ["register_send"]},
    )

    delivery_row = db_session.get(NotificationDelivery, delivery.delivery_id)
    assert delivery_row is not None
    delivery_row.sent_at = datetime.now(timezone.utc) - timedelta(minutes=120)
    db_session.add(delivery_row)
    db_session.commit()

    recent = await mcp_client.get_channel_history(
        test_user.id, ChannelType.email, window_minutes=60
    )
    all_history = await mcp_client.get_channel_history(
        test_user.id, ChannelType.email, window_minutes=None
    )

    assert recent == []
    assert len(all_history) == 1
