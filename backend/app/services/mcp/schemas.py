import uuid
from datetime import datetime
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.models.notification import ChannelType, DeliveryStatus


class UserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    email: str
    full_name: str | None = None
    is_active: bool = True
    preferences: dict[str, Any] = Field(default_factory=dict)


class ConfigValidation(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)
    channel: ChannelType
    is_enabled: bool = True
    config: dict[str, Any] = Field(default_factory=dict)


class ChannelLogEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    delivery_id: uuid.UUID
    notification_id: uuid.UUID
    channel: ChannelType
    status: DeliveryStatus
    details: dict[str, Any]
    sent_at: datetime


class LogNotificationResult(BaseModel):
    delivery_id: uuid.UUID
    notification_id: uuid.UUID
    channel: ChannelType
    status: DeliveryStatus
    sent_at: datetime


class NotificationMCPClient(Protocol):
    async def get_user_profile(self, user_id: uuid.UUID) -> UserProfile: ...

    async def validate_channel_config(
        self, user_id: uuid.UUID, channel: ChannelType
    ) -> ConfigValidation: ...

    async def log_notification(
        self,
        *,
        notification_id: uuid.UUID,
        channel: ChannelType,
        status: DeliveryStatus,
        details: dict[str, Any],
    ) -> LogNotificationResult: ...

    async def get_channel_history(
        self,
        user_id: uuid.UUID,
        channel: ChannelType,
        *,
        window_minutes: int | None = None,
        limit: int = 20,
    ) -> list[ChannelLogEntry]: ...
