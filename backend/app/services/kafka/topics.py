import logging

from aiokafka.admin import AIOKafkaAdminClient, NewTopic
from aiokafka.errors import TopicAlreadyExistsError

from app.core.config import settings

logger = logging.getLogger(__name__)


async def ensure_kafka_topics() -> None:
    if not settings.KAFKA_ENABLED or settings.KAFKA_IN_MEMORY:
        return

    topics = [
        settings.KAFKA_TOPIC_CREATED,
        settings.KAFKA_TOPIC_SENT,
        settings.KAFKA_TOPIC_FAILED,
        settings.KAFKA_TOPIC_RETRY,
        settings.KAFKA_TOPIC_DLQ,
    ]
    admin = AIOKafkaAdminClient(
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
    )
    await admin.start()
    try:
        existing = set(await admin.list_topics())
        new_topics = [
            NewTopic(name=topic, num_partitions=3, replication_factor=1)
            for topic in topics
            if topic not in existing
        ]
        if not new_topics:
            return
        await admin.create_topics(new_topics)
        logger.info("Created Kafka topics: %s", [topic.name for topic in new_topics])
    except TopicAlreadyExistsError:
        logger.debug("Kafka topics already exist")
    finally:
        await admin.close()
