import uuid
from datetime import datetime, timezone

from app.models.notification import ChannelType, DeliveryStatus
from app.services.mcp.schemas import (
    ChannelLogEntry,
    ConfigValidation,
    LogNotificationResult,
    UserProfile,
)


class FakeMCPClient:
    def __init__(
        self,
        *,
        user_id: uuid.UUID,
        profile: UserProfile | None = None,
        config_valid: bool = True,
        config_errors: list[str] | None = None,
        channel_history: list[ChannelLogEntry] | None = None,
    ) -> None:
        self._user_id = user_id
        self._profile = profile or UserProfile(
            user_id=user_id,
            email="user@example.com",
            full_name="Test User",
            is_active=True,
        )
        self._config_valid = config_valid
        self._config_errors = config_errors or []
        self._channel_history = channel_history or []
        self.logged_notifications: list[dict] = []

    async def get_user_profile(self, user_id: uuid.UUID) -> UserProfile:
        if user_id != self._user_id:
            raise ValueError(f"User not found: {user_id}")
        return self._profile

    async def validate_channel_config(
        self, user_id: uuid.UUID, channel: ChannelType
    ) -> ConfigValidation:
        return ConfigValidation(
            valid=self._config_valid,
            errors=list(self._config_errors),
            channel=channel,
            is_enabled=self._config_valid,
        )

    async def log_notification(self, **kwargs) -> LogNotificationResult:
        self.logged_notifications.append(kwargs)
        return LogNotificationResult(
            delivery_id=uuid.uuid4(),
            notification_id=kwargs["notification_id"],
            channel=kwargs["channel"],
            status=kwargs["status"],
            sent_at=datetime.now(timezone.utc),
        )

    async def get_channel_history(
        self,
        user_id: uuid.UUID,
        channel: ChannelType,
        *,
        window_minutes: int | None = None,
        limit: int = 20,
    ) -> list[ChannelLogEntry]:
        return self._channel_history[:limit]
