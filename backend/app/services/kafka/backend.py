import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Protocol

from app.core.config import settings
from app.services.kafka.schemas import (
    ConsumedEvent,
    DispatchInbound,
    NotificationCreatedEvent,
    NotificationDlqEvent,
    NotificationFailedEvent,
    NotificationRetryEvent,
    NotificationSentEvent,
)


@dataclass
class KafkaMessagePayload:
    value: bytes
    headers: list[tuple[str, bytes]]


@dataclass
class _QueuedMessage:
    key: bytes
    value: bytes
    headers: list[tuple[str, bytes]]
    committed: asyncio.Event = field(default_factory=asyncio.Event)


_SHUTDOWN_SENTINEL = object()


class KafkaMessaging(Protocol):
    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    async def publish_created(self, event: NotificationCreatedEvent) -> None: ...

    async def publish_retry(self, event: NotificationRetryEvent) -> None: ...

    async def publish_sent(self, event: NotificationSentEvent) -> None: ...

    async def publish_failed(self, event: NotificationFailedEvent) -> None: ...

    async def publish_dlq(self, event: NotificationDlqEvent) -> None: ...

    def consume_dispatch(self) -> AsyncIterator[ConsumedEvent[DispatchInbound]]: ...

    def consume_failed(self) -> AsyncIterator[ConsumedEvent[NotificationFailedEvent]]: ...


class NullKafkaMessaging:
    """No-op backend used when Kafka is disabled."""

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        return None

    async def publish_created(self, event: NotificationCreatedEvent) -> None:
        return None

    async def publish_retry(self, event: NotificationRetryEvent) -> None:
        return None

    async def publish_sent(self, event: NotificationSentEvent) -> None:
        return None

    async def publish_failed(self, event: NotificationFailedEvent) -> None:
        return None

    async def publish_dlq(self, event: NotificationDlqEvent) -> None:
        return None

    async def consume_dispatch(self) -> AsyncIterator[ConsumedEvent[DispatchInbound]]:
        if False:  # pragma: no cover - makes this an async generator
            yield
        return

    async def consume_failed(self) -> AsyncIterator[ConsumedEvent[NotificationFailedEvent]]:
        if False:  # pragma: no cover
            yield
        return


class InMemoryKafkaMessaging:
    """In-process queue for tests without a real broker."""

    def __init__(self) -> None:
        self._started = False
        self._dispatch_queue: asyncio.Queue[_QueuedMessage] = asyncio.Queue()
        self._failed_bridge_queue: asyncio.Queue[_QueuedMessage] = asyncio.Queue()
        self.published_created: list[NotificationCreatedEvent] = []
        self.published_retry: list[NotificationRetryEvent] = []
        self.published_sent: list[NotificationSentEvent] = []
        self.published_failed: list[NotificationFailedEvent] = []
        self.published_dlq: list[NotificationDlqEvent] = []

    async def start(self) -> None:
        self._started = True

    async def stop(self) -> None:
        if self._started:
            self._started = False
            await self._dispatch_queue.put(_SHUTDOWN_SENTINEL)
            await self._failed_bridge_queue.put(_SHUTDOWN_SENTINEL)

    async def publish_created(self, event: NotificationCreatedEvent) -> None:
        if not self._started:
            raise RuntimeError("InMemoryKafkaMessaging is not started")
        self.published_created.append(event)
        message = _QueuedMessage(
            key=str(event.notification_id).encode(),
            value=event.model_dump_json().encode(),
            headers=_headers_for_created(event),
        )
        await self._dispatch_queue.put(message)

    async def publish_retry(self, event: NotificationRetryEvent) -> None:
        if not self._started:
            raise RuntimeError("InMemoryKafkaMessaging is not started")
        self.published_retry.append(event)
        message = _QueuedMessage(
            key=str(event.notification_id).encode(),
            value=event.model_dump_json().encode(),
            headers=_headers_for_retry(event),
        )
        await self._dispatch_queue.put(message)

    async def publish_sent(self, event: NotificationSentEvent) -> None:
        if not self._started:
            raise RuntimeError("InMemoryKafkaMessaging is not started")
        self.published_sent.append(event)

    async def publish_failed(self, event: NotificationFailedEvent) -> None:
        if not self._started:
            raise RuntimeError("InMemoryKafkaMessaging is not started")
        self.published_failed.append(event)
        message = _QueuedMessage(
            key=str(event.notification_id).encode(),
            value=event.model_dump_json().encode(),
            headers=_headers_for_event(event.event_type),
        )
        await self._failed_bridge_queue.put(message)

    async def publish_dlq(self, event: NotificationDlqEvent) -> None:
        if not self._started:
            raise RuntimeError("InMemoryKafkaMessaging is not started")
        self.published_dlq.append(event)

    async def consume_dispatch(self) -> AsyncIterator[ConsumedEvent[DispatchInbound]]:
        if not self._started:
            raise RuntimeError("InMemoryKafkaMessaging is not started")
        while True:
            message = await self._dispatch_queue.get()
            if message is _SHUTDOWN_SENTINEL:
                break

            async def commit(msg: _QueuedMessage = message) -> None:
                msg.committed.set()

            yield ConsumedEvent(
                event=_parse_dispatch_message(message),
                commit=commit,
            )

    async def consume_failed(self) -> AsyncIterator[ConsumedEvent[NotificationFailedEvent]]:
        if not self._started:
            raise RuntimeError("InMemoryKafkaMessaging is not started")
        while True:
            message = await self._failed_bridge_queue.get()
            if message is _SHUTDOWN_SENTINEL:
                break

            async def commit(msg: _QueuedMessage = message) -> None:
                msg.committed.set()

            yield ConsumedEvent(
                event=NotificationFailedEvent.model_validate_json(message.value),
                commit=commit,
            )


_messaging: KafkaMessaging | None = None


def get_messaging() -> KafkaMessaging:
    global _messaging
    if _messaging is None:
        _messaging = _build_default_messaging()
    return _messaging


def set_messaging(backend: KafkaMessaging) -> None:
    global _messaging
    _messaging = backend


def reset_messaging() -> None:
    global _messaging
    _messaging = None


def _build_default_messaging() -> KafkaMessaging:
    if settings.KAFKA_IN_MEMORY:
        return InMemoryKafkaMessaging()
    if settings.KAFKA_ENABLED:
        from app.services.kafka.producer import AIOKafkaMessaging

        return AIOKafkaMessaging()
    return NullKafkaMessaging()


def _headers_for_created(event: NotificationCreatedEvent) -> list[tuple[str, bytes]]:
    headers = [("event_type", event.event_type.encode())]
    if event.correlation_id is not None:
        headers.append(("correlation_id", str(event.correlation_id).encode()))
    return headers


def _headers_for_retry(event: NotificationRetryEvent) -> list[tuple[str, bytes]]:
    headers = [
        ("event_type", event.event_type.encode()),
        ("attempt", str(event.attempt).encode()),
    ]
    if event.correlation_id is not None:
        headers.append(("correlation_id", str(event.correlation_id).encode()))
    return headers


def _headers_for_event(event_type: str) -> list[tuple[str, bytes]]:
    return [("event_type", event_type.encode())]


def _parse_dispatch_message(message: KafkaMessagePayload) -> DispatchInbound:
    headers = {key: value.decode() for key, value in message.headers}
    event_type = headers.get("event_type", "notification.created")
    if event_type == "notification.retry":
        retry = NotificationRetryEvent.model_validate_json(message.value)
        return DispatchInbound(
            notification_id=retry.notification_id,
            user_id=retry.user_id,
            attempt=retry.attempt,
            source="retry",
            previous_error=retry.previous_error,
        )
    created = NotificationCreatedEvent.model_validate_json(message.value)
    return DispatchInbound(
        notification_id=created.notification_id,
        user_id=created.user_id,
        attempt=0,
        source="created",
    )
