import uuid

from sqlalchemy.orm import Session

from app import crud
from app.models.notification import ChannelType
from app.services.mcp.schemas import ChannelLogEntry


async def get_channel_history(
    *,
    session: Session,
    user_id: uuid.UUID,
    channel: ChannelType,
    window_minutes: int | None = None,
    limit: int = 20,
) -> list[ChannelLogEntry]:
    deliveries = crud.list_channel_delivery_history(
        session=session,
        user_id=user_id,
        channel=channel,
        window_minutes=window_minutes,
        limit=limit,
    )
    return [
        ChannelLogEntry(
            delivery_id=delivery.id,
            notification_id=delivery.notification_id,
            channel=delivery.channel,
            status=delivery.status,
            details=delivery.details,
            sent_at=delivery.sent_at,
        )
        for delivery in deliveries
    ]
