import re
from datetime import datetime, timezone

from app.models.notification import ChannelType, DeliveryStatus, Notification
from app.services.channels.base import DeliveryResult

_SMS_MAX_LENGTH = 160
_PHONE_RE = re.compile(r"^\+?[0-9]{7,15}$")


def _validate_phone(recipient: str) -> str | None:
    normalized = recipient.replace(" ", "").replace("-", "")
    if not _PHONE_RE.match(normalized):
        return "Invalid phone number format"
    return None


class SmsSender:
    channel = ChannelType.sms

    def send(self, *, notification: Notification, recipient: str) -> DeliveryResult:
        steps: list[str] = ["validate_phone"]
        error = _validate_phone(recipient)
        if error:
            return DeliveryResult(
                status=DeliveryStatus.failed,
                details={"steps": steps, "phone_number": recipient},
                error=error,
            )

        content_length = len(notification.content)
        if content_length > _SMS_MAX_LENGTH:
            return DeliveryResult(
                status=DeliveryStatus.failed,
                details={
                    "steps": ["validate_phone", "validate_content_length"],
                    "phone_number": recipient,
                    "content_length": content_length,
                    "max_length": _SMS_MAX_LENGTH,
                },
                error=f"SMS content exceeds {_SMS_MAX_LENGTH} characters",
            )
        steps.append("validate_content_length")

        sent_at = datetime.now(timezone.utc).isoformat()
        steps.append("register_send")

        return DeliveryResult(
            status=DeliveryStatus.success,
            details={
                "steps": steps,
                "phone_number": recipient,
                "content_length": content_length,
                "registered_at": sent_at,
            },
        )
