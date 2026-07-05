"""Kafka notification worker — consumes dispatch and retry events."""

import asyncio
import logging
import signal
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import settings
from app.services.kafka.bridge import run_failed_bridge_loop
from app.services.kafka.handlers.dispatch import handle_dispatch_event
from app.services.kafka.consumer import (
    init_messaging,
    run_dispatch_consumer_loop,
    shutdown_messaging,
)

logger = logging.getLogger(__name__)


def _register_shutdown_handlers(stop_event: asyncio.Event) -> None:
    loop = asyncio.get_running_loop()

    def _request_shutdown(sig: signal.Signals) -> None:
        logger.info("Shutdown requested (%s)", sig.name)
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _request_shutdown, sig)
        except NotImplementedError:
            signal.signal(sig, lambda signum, _frame: stop_event.set())


async def run_worker() -> None:
    if not settings.KAFKA_ENABLED and not settings.KAFKA_IN_MEMORY:
        raise RuntimeError(
            "KAFKA_ENABLED or KAFKA_IN_MEMORY must be true to run the worker"
        )

    stop_event = asyncio.Event()
    _register_shutdown_handlers(stop_event)

    await init_messaging()
    logger.info("Notification worker started")

    consumer_task = asyncio.create_task(
        run_dispatch_consumer_loop(handle_dispatch_event)
    )
    bridge_task = None
    if settings.N8N_FAILED_WEBHOOK_URL:
        bridge_task = asyncio.create_task(run_failed_bridge_loop())

    try:
        await stop_event.wait()
    finally:
        await shutdown_messaging()
        for task in (consumer_task, bridge_task):
            if task is not None and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        logger.info("Notification worker stopped")


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    await run_worker()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except RuntimeError as exc:
        logging.error("%s", exc)
        sys.exit(1)
