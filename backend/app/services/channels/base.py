from dataclasses import dataclass
from typing import Any, Protocol

from app.models.notification import ChannelType, DeliveryStatus, Notification


@dataclass(frozen=True)
class DeliveryResult:
    status: DeliveryStatus
    details: dict[str, Any]
    error: str | None = None


class ChannelSender(Protocol):
    channel: ChannelType

    def send(self, *, notification: Notification, recipient: str) -> DeliveryResult: ...
