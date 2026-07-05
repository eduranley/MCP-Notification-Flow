from datetime import datetime, timezone

from app.models.notification import Notification


def should_defer_dispatch(notification: Notification) -> bool:
    if notification.scheduled_at is None:
        return False
    scheduled_at = notification.scheduled_at
    if scheduled_at.tzinfo is None:
        scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)
    return scheduled_at > datetime.now(timezone.utc)
