import asyncio

import pytest

from app.services.kafka import get_messaging
from app.services.kafka.backend import InMemoryKafkaMessaging, reset_messaging, set_messaging
from app.services.kafka.consumer import run_dispatch_consumer_loop
from app.services.kafka.handlers.dispatch import handle_dispatch_event


@pytest.fixture()
def in_memory_messaging():
    backend = InMemoryKafkaMessaging()
    set_messaging(backend)
    yield backend
    reset_messaging()


@pytest.fixture()
async def started_messaging(in_memory_messaging):
    await in_memory_messaging.start()
    yield in_memory_messaging
    await in_memory_messaging.stop()


@pytest.fixture()
async def kafka_worker_runner(patched_worker_session, kafka_authenticated_client):
    """Run the LangGraph dispatch handler against the in-memory Kafka backend."""
    backend = get_messaging()
    consumer_task = asyncio.create_task(
        run_dispatch_consumer_loop(handle_dispatch_event)
    )
    yield consumer_task
    await backend.stop()
    if not consumer_task.done():
        consumer_task.cancel()
        try:
            await consumer_task
        except asyncio.CancelledError:
            pass
