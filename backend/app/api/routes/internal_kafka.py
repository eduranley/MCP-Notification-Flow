import uuid

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel

from app.core.config import settings
from app.services.kafka.consumer import (
    publish_notification_dlq,
    publish_notification_retry,
)

router = APIRouter(prefix="/internal/kafka", tags=["internal-kafka"])


class KafkaRetryRequest(BaseModel):
    notification_id: uuid.UUID
    user_id: uuid.UUID
    attempt: int = 0
    previous_error: str | None = None


class KafkaDlqRequest(BaseModel):
    notification_id: uuid.UUID
    user_id: uuid.UUID
    error: str
    attempt: int


def _verify_internal_api_key(x_internal_api_key: str | None) -> None:
    expected = settings.KAFKA_INTERNAL_API_KEY
    if not expected:
        return
    if x_internal_api_key != expected:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid internal API key",
        )


@router.post("/retry", status_code=status.HTTP_202_ACCEPTED)
async def enqueue_retry(
    body: KafkaRetryRequest,
    x_internal_api_key: str | None = Header(default=None, alias="X-Internal-Api-Key"),
) -> dict[str, str]:
    """Enqueue a notification retry (used by n8n Kafka backoff workflow)."""
    _verify_internal_api_key(x_internal_api_key)
    event = await publish_notification_retry(
        notification_id=body.notification_id,
        user_id=body.user_id,
        attempt=body.attempt,
        previous_error=body.previous_error,
    )
    return {
        "status": "queued",
        "event_id": str(event.event_id),
        "topic": settings.KAFKA_TOPIC_RETRY,
    }


@router.post("/dlq", status_code=status.HTTP_202_ACCEPTED)
async def enqueue_dlq(
    body: KafkaDlqRequest,
    x_internal_api_key: str | None = Header(default=None, alias="X-Internal-Api-Key"),
) -> dict[str, str]:
    """Move a notification to the dead-letter queue after max retries."""
    _verify_internal_api_key(x_internal_api_key)
    event = await publish_notification_dlq(
        notification_id=body.notification_id,
        user_id=body.user_id,
        error=body.error,
        attempt=body.attempt,
    )
    return {
        "status": "dlq",
        "event_id": str(event.event_id),
        "topic": settings.KAFKA_TOPIC_DLQ,
    }
