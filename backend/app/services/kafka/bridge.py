import logging

import httpx

from app.core.config import settings
from app.services.kafka.consumer import consume_failed_events

logger = logging.getLogger(__name__)


async def run_failed_bridge_loop() -> None:
    """Forward notifications.failed events to the n8n webhook for retry orchestration."""
    if not settings.N8N_FAILED_WEBHOOK_URL:
        logger.info("N8N_FAILED_WEBHOOK_URL not set; failed-event bridge disabled")
        return

    async for consumed in consume_failed_events():
        try:
            await _post_failed_event(consumed.event)
            await consumed.commit()
        except Exception:
            logger.exception(
                "Failed to bridge notification.failed notification_id=%s",
                consumed.event.notification_id,
            )
            raise


async def _post_failed_event(event) -> None:
    payload = event.model_dump(mode="json")
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            settings.N8N_FAILED_WEBHOOK_URL,
            json=payload,
        )
        response.raise_for_status()
    logger.info(
        "Bridged notification.failed to n8n notification_id=%s attempt=%s",
        event.notification_id,
        event.attempt,
    )
