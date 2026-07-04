from app.models import ChannelType, NotificationCreate
from app.services.notification_sender import resolve_recipient, send_notification
from app import crud


def test_email_send_uses_user_email_and_succeeds(db_session, test_user):
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Hola",
            content="Mensaje de prueba",
            channel=ChannelType.email,
        ),
    )

    delivery = send_notification(
        session=db_session, notification=notification, user=test_user
    )

    db_session.refresh(notification)
    assert notification.status.value == "sent"
    assert notification.recipient == test_user.email
    assert delivery.status.value == "success"
    assert "generate_template" in delivery.details["steps"]


def test_sms_send_fails_when_content_exceeds_160_chars(db_session, test_user):
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="SMS",
            content="x" * 161,
            channel=ChannelType.sms,
            recipient="+5491112345678",
        ),
    )

    delivery = send_notification(
        session=db_session, notification=notification, user=test_user
    )

    db_session.refresh(notification)
    assert notification.status.value == "failed"
    assert delivery.status.value == "failed"
    assert "160" in delivery.details["error"]


def test_sms_send_succeeds_with_valid_phone(db_session, test_user):
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="SMS",
            content="Hola",
            channel=ChannelType.sms,
            recipient="+5491112345678",
        ),
    )

    delivery = send_notification(
        session=db_session, notification=notification, user=test_user
    )

    db_session.refresh(notification)
    assert notification.status.value == "sent"
    assert delivery.details["phone_number"] == "+5491112345678"


def test_push_send_fails_with_short_device_token(db_session, test_user):
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Push",
            content="Alerta",
            channel=ChannelType.push,
            recipient="short",
        ),
    )

    delivery = send_notification(
        session=db_session, notification=notification, user=test_user
    )

    db_session.refresh(notification)
    assert notification.status.value == "failed"
    assert delivery.details["error"] == "Invalid device token"


def test_push_send_succeeds_with_valid_token(db_session, test_user):
    token = "a" * 32
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Push",
            content="Alerta",
            channel=ChannelType.push,
            recipient=token,
        ),
    )

    delivery = send_notification(
        session=db_session, notification=notification, user=test_user
    )

    db_session.refresh(notification)
    assert notification.status.value == "sent"
    assert delivery.details["payload"]["title"] == "Push"
    assert delivery.details["delivery_state"] == "delivered_simulated"


def test_resolve_recipient_email_uses_user_email(db_session, test_user):
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="T",
            content="C",
            channel=ChannelType.email,
        ),
    )

    assert resolve_recipient(notification=notification, user=test_user) == test_user.email
