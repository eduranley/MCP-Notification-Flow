import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, Field

EventT = TypeVar("EventT")


class NotificationCreatedEvent(BaseModel):
    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    event_type: Literal["notification.created"] = "notification.created"
    notification_id: uuid.UUID
    user_id: uuid.UUID
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    correlation_id: uuid.UUID | None = None


class NotificationSentEvent(BaseModel):
    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    event_type: Literal["notification.sent"] = "notification.sent"
    notification_id: uuid.UUID
    user_id: uuid.UUID
    channel: str
    delivery_id: uuid.UUID
    sent_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class NotificationFailedEvent(BaseModel):
    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    event_type: Literal["notification.failed"] = "notification.failed"
    notification_id: uuid.UUID
    user_id: uuid.UUID
    error: str
    attempt: int = 1
    failed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class NotificationRetryEvent(BaseModel):
    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    event_type: Literal["notification.retry"] = "notification.retry"
    notification_id: uuid.UUID
    user_id: uuid.UUID
    attempt: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    correlation_id: uuid.UUID | None = None
    previous_error: str | None = None


class NotificationDlqEvent(BaseModel):
    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    event_type: Literal["notification.dlq"] = "notification.dlq"
    notification_id: uuid.UUID
    user_id: uuid.UUID
    error: str
    attempt: int
    dlq_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass(frozen=True)
class DispatchInbound:
    notification_id: uuid.UUID
    user_id: uuid.UUID
    attempt: int
    source: Literal["created", "retry"]
    previous_error: str | None = None


@dataclass
class ConsumedEvent(Generic[EventT]):
    event: EventT
    commit: Callable[[], Awaitable[None]]
