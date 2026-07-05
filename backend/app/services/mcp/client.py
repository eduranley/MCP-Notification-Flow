import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models.notification import ChannelType, DeliveryStatus
from app.services.mcp.schemas import (
    ChannelLogEntry,
    ConfigValidation,
    LogNotificationResult,
    NotificationMCPClient,
    UserProfile,
)
from app.services.mcp.tools.get_channel_history import get_channel_history
from app.services.mcp.tools.get_user_profile import get_user_profile
from app.services.mcp.tools.log_notification import log_notification
from app.services.mcp.tools.validate_channel_config import validate_channel_config


class InProcessMCPClient:
    """In-process MCP client that invokes tool handlers with a shared SQLAlchemy session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    async def get_user_profile(self, user_id: uuid.UUID) -> UserProfile:
        return await get_user_profile(session=self._session, user_id=user_id)

    async def validate_channel_config(
        self, user_id: uuid.UUID, channel: ChannelType
    ) -> ConfigValidation:
        return await validate_channel_config(
            session=self._session, user_id=user_id, channel=channel
        )

    async def log_notification(
        self,
        *,
        notification_id: uuid.UUID,
        channel: ChannelType,
        status: DeliveryStatus,
        details: dict[str, Any],
    ) -> LogNotificationResult:
        return await log_notification(
            session=self._session,
            notification_id=notification_id,
            channel=channel,
            status=status,
            details=details,
        )

    async def get_channel_history(
        self,
        user_id: uuid.UUID,
        channel: ChannelType,
        *,
        window_minutes: int | None = None,
        limit: int = 20,
    ) -> list[ChannelLogEntry]:
        return await get_channel_history(
            session=self._session,
            user_id=user_id,
            channel=channel,
            window_minutes=window_minutes,
            limit=limit,
        )


def create_mcp_client(session: Session) -> NotificationMCPClient:
    return InProcessMCPClient(session)
