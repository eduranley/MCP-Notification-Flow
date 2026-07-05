import uuid
from typing import Any

from sqlalchemy.orm import Session

from app import crud
from app.models.notification import ChannelType, DeliveryStatus
from app.services.mcp.schemas import LogNotificationResult


async def log_notification(
    *,
    session: Session,
    notification_id: uuid.UUID,
    channel: ChannelType,
    status: DeliveryStatus,
    details: dict[str, Any],
) -> LogNotificationResult:
    delivery = crud.create_delivery_log(
        session=session,
        notification_id=notification_id,
        channel=channel,
        status=status,
        details=details,
    )
    return LogNotificationResult(
        delivery_id=delivery.id,
        notification_id=delivery.notification_id,
        channel=delivery.channel,
        status=delivery.status,
        sent_at=delivery.sent_at,
    )
