import pytest
from sqlalchemy import select

from app.models import ChannelType, DeliveryStatus
from app.models.notification import NotificationDelivery


@pytest.mark.asyncio
async def test_log_notification_persists_delivery(
    mcp_client, sample_notification, db_session
):
    details = {"steps": ["register_send"], "recipient": "mcp@example.com"}

    result = await mcp_client.log_notification(
        notification_id=sample_notification.id,
        channel=ChannelType.email,
        status=DeliveryStatus.success,
        details=details,
    )

    assert result.notification_id == sample_notification.id
    assert result.channel == ChannelType.email
    assert result.status == DeliveryStatus.success
    assert result.delivery_id is not None

    stored = db_session.scalars(
        select(NotificationDelivery).where(
            NotificationDelivery.notification_id == sample_notification.id
        )
    ).all()
    assert len(stored) == 1
    assert stored[0].details == details
