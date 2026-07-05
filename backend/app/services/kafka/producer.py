import logging
from collections.abc import AsyncIterator

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer

from app.core.config import settings
from app.services.kafka.backend import (
    KafkaMessagePayload,
    _headers_for_created,
    _headers_for_event,
    _headers_for_retry,
    _parse_dispatch_message,
)
from app.services.kafka.schemas import (
    ConsumedEvent,
    DispatchInbound,
    NotificationCreatedEvent,
    NotificationDlqEvent,
    NotificationFailedEvent,
    NotificationRetryEvent,
    NotificationSentEvent,
)

logger = logging.getLogger(__name__)


class AIOKafkaMessaging:
    """Kafka messaging backed by aiokafka producer and consumer."""

    def __init__(self) -> None:
        self._producer: AIOKafkaProducer | None = None
        self._dispatch_consumer: AIOKafkaConsumer | None = None
        self._failed_consumer: AIOKafkaConsumer | None = None
        self._running = False

    async def start(self) -> None:
        if self._running:
            return
        self._producer = AIOKafkaProducer(
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        )
        await self._producer.start()
        self._running = True
        logger.info(
            "Kafka producer started (bootstrap=%s)",
            settings.KAFKA_BOOTSTRAP_SERVERS,
        )

    async def stop(self) -> None:
        if self._dispatch_consumer is not None:
            await self._dispatch_consumer.stop()
            self._dispatch_consumer = None
        if self._failed_consumer is not None:
            await self._failed_consumer.stop()
            self._failed_consumer = None
        if self._producer is not None:
            await self._producer.stop()
            self._producer = None
        self._running = False
        logger.info("Kafka producer stopped")

    async def publish_created(self, event: NotificationCreatedEvent) -> None:
        await self._send_event(
            settings.KAFKA_TOPIC_CREATED,
            event.notification_id,
            event.model_dump_json(),
            _headers_for_created(event),
        )

    async def publish_retry(self, event: NotificationRetryEvent) -> None:
        await self._send_event(
            settings.KAFKA_TOPIC_RETRY,
            event.notification_id,
            event.model_dump_json(),
            _headers_for_retry(event),
        )

    async def publish_sent(self, event: NotificationSentEvent) -> None:
        await self._send_event(
            settings.KAFKA_TOPIC_SENT,
            event.notification_id,
            event.model_dump_json(),
            _headers_for_event(event.event_type),
        )

    async def publish_failed(self, event: NotificationFailedEvent) -> None:
        await self._send_event(
            settings.KAFKA_TOPIC_FAILED,
            event.notification_id,
            event.model_dump_json(),
            _headers_for_event(event.event_type),
        )

    async def publish_dlq(self, event: NotificationDlqEvent) -> None:
        await self._send_event(
            settings.KAFKA_TOPIC_DLQ,
            event.notification_id,
            event.model_dump_json(),
            _headers_for_event(event.event_type),
        )

    async def _send_event(
        self,
        topic: str,
        notification_id,
        payload: str,
        headers: list[tuple[str, bytes]],
    ) -> None:
        if self._producer is None:
            raise RuntimeError("AIOKafkaMessaging producer is not started")
        await self._producer.send_and_wait(
            topic,
            key=str(notification_id).encode(),
            value=payload.encode(),
            headers=headers,
        )

    async def consume_dispatch(self) -> AsyncIterator[ConsumedEvent[DispatchInbound]]:
        if not self._running:
            raise RuntimeError("AIOKafkaMessaging is not started")

        self._dispatch_consumer = AIOKafkaConsumer(
            settings.KAFKA_TOPIC_CREATED,
            settings.KAFKA_TOPIC_RETRY,
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            group_id=settings.KAFKA_CONSUMER_GROUP,
            enable_auto_commit=False,
            auto_offset_reset="earliest",
        )
        await self._dispatch_consumer.start()
        logger.info(
            "Kafka dispatch consumer started (topics=%s,%s group=%s)",
            settings.KAFKA_TOPIC_CREATED,
            settings.KAFKA_TOPIC_RETRY,
            settings.KAFKA_CONSUMER_GROUP,
        )

        try:
            async for message in self._dispatch_consumer:
                headers = [(key, value) for key, value in (message.headers or [])]
                event = _parse_dispatch_message(
                    KafkaMessagePayload(value=message.value, headers=headers)
                )

                async def commit(msg=message) -> None:
                    if self._dispatch_consumer is not None:
                        await self._dispatch_consumer.commit(
                            {msg.topic_partition: msg.offset + 1}
                        )

                yield ConsumedEvent(event=event, commit=commit)
        finally:
            if self._dispatch_consumer is not None:
                await self._dispatch_consumer.stop()
                self._dispatch_consumer = None
            logger.info("Kafka dispatch consumer stopped")

    async def consume_failed(self) -> AsyncIterator[ConsumedEvent[NotificationFailedEvent]]:
        if not self._running:
            raise RuntimeError("AIOKafkaMessaging is not started")

        self._failed_consumer = AIOKafkaConsumer(
            settings.KAFKA_TOPIC_FAILED,
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            group_id=settings.KAFKA_FAILED_BRIDGE_GROUP,
            enable_auto_commit=False,
            auto_offset_reset="earliest",
        )
        await self._failed_consumer.start()
        logger.info(
            "Kafka failed bridge consumer started (topic=%s group=%s)",
            settings.KAFKA_TOPIC_FAILED,
            settings.KAFKA_FAILED_BRIDGE_GROUP,
        )

        try:
            async for message in self._failed_consumer:
                event = NotificationFailedEvent.model_validate_json(message.value)

                async def commit(msg=message) -> None:
                    if self._failed_consumer is not None:
                        await self._failed_consumer.commit(
                            {msg.topic_partition: msg.offset + 1}
                        )

                yield ConsumedEvent(event=event, commit=commit)
        finally:
            if self._failed_consumer is not None:
                await self._failed_consumer.stop()
                self._failed_consumer = None
            logger.info("Kafka failed bridge consumer stopped")
