from app.core.config import settings
from app.models.notification import DeliveryStatus
from app.services.mcp.schemas import ChannelLogEntry


def exceeds_retry_limit(history: list[ChannelLogEntry]) -> bool:
    recent_failures = [
        entry for entry in history if entry.status == DeliveryStatus.failed
    ]
    return len(recent_failures) >= settings.RATE_LIMIT_MAX_RETRIES
