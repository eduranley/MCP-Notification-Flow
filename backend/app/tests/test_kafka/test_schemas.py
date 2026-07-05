import uuid

from app.services.kafka.schemas import NotificationCreatedEvent


def test_notification_created_event_defaults():
    notification_id = uuid.uuid4()
    user_id = uuid.uuid4()
    event = NotificationCreatedEvent(
        notification_id=notification_id,
        user_id=user_id,
    )
    assert event.event_type == "notification.created"
    assert event.notification_id == notification_id
    assert event.user_id == user_id
    assert event.correlation_id is None
    assert event.event_id is not None
    assert event.created_at is not None


def test_notification_created_event_roundtrip_json():
    event = NotificationCreatedEvent(
        notification_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        correlation_id=uuid.uuid4(),
    )
    restored = NotificationCreatedEvent.model_validate_json(event.model_dump_json())
    assert restored == event
