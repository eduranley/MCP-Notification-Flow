import pytest

from app.core.config import settings


@pytest.mark.asyncio
async def test_ensure_kafka_topics_skips_when_disabled(monkeypatch):
    from app.services.kafka.topics import ensure_kafka_topics

    monkeypatch.setattr(settings, "KAFKA_ENABLED", False)
    monkeypatch.setattr(settings, "KAFKA_IN_MEMORY", False)
    await ensure_kafka_topics()
