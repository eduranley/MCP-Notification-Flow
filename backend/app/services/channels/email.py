import re
from datetime import datetime, timezone

from app.models.notification import ChannelType, DeliveryStatus, Notification
from app.services.channels.base import DeliveryResult

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_email(recipient: str) -> str | None:
    if not _EMAIL_RE.match(recipient):
        return "Invalid email recipient format"
    return None


def _build_email_template(*, title: str, content: str, recipient: str) -> str:
    return (
        f"<html><body>"
        f"<h1>{title}</h1>"
        f"<p>{content}</p>"
        f"<hr><small>To: {recipient}</small>"
        f"</body></html>"
    )


class EmailSender:
    channel = ChannelType.email

    def send(self, *, notification: Notification, recipient: str) -> DeliveryResult:
        steps: list[str] = []
        error = _validate_email(recipient)
        if error:
            return DeliveryResult(
                status=DeliveryStatus.failed,
                details={"steps": ["validate_recipient"], "recipient": recipient},
                error=error,
            )
        steps.append("validate_recipient")

        template = _build_email_template(
            title=notification.title,
            content=notification.content,
            recipient=recipient,
        )
        steps.append("generate_template")

        sent_at = datetime.now(timezone.utc).isoformat()
        steps.append("register_send")

        return DeliveryResult(
            status=DeliveryStatus.success,
            details={
                "steps": steps,
                "recipient": recipient,
                "template_preview": template[:200],
                "registered_at": sent_at,
            },
        )
