from datetime import datetime, timezone

from app.models.notification import ChannelType, DeliveryStatus, Notification
from app.services.channels.base import DeliveryResult

_MIN_DEVICE_TOKEN_LENGTH = 16


class PushSender:
    channel = ChannelType.push

    def send(self, *, notification: Notification, recipient: str) -> DeliveryResult:
        steps: list[str] = ["validate_device_token"]
        if len(recipient) < _MIN_DEVICE_TOKEN_LENGTH:
            return DeliveryResult(
                status=DeliveryStatus.failed,
                details={
                    "steps": steps,
                    "device_token_length": len(recipient),
                    "min_length": _MIN_DEVICE_TOKEN_LENGTH,
                },
                error="Invalid device token",
            )

        payload = {
            "title": notification.title,
            "body": notification.content,
        }
        steps.append("format_payload")

        sent_at = datetime.now(timezone.utc).isoformat()
        delivery_state = "delivered_simulated"
        steps.append("register_send")

        return DeliveryResult(
            status=DeliveryStatus.success,
            details={
                "steps": steps,
                "device_token": recipient[:8] + "...",
                "payload": payload,
                "delivery_state": delivery_state,
                "registered_at": sent_at,
            },
        )
