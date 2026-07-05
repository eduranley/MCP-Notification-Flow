import pytest

from app.models import ChannelType, NotificationCreate
from app.services.agents.registry import CHANNEL_AGENTS
from app.services.graph import dispatch_notification, resolve_recipient
from app import crud


@pytest.mark.asyncio
async def test_graph_email_send_uses_user_email_and_succeeds(db_session, test_user):
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Hola",
            content="Mensaje de prueba",
            channel=ChannelType.email,
        ),
    )

    delivery = await dispatch_notification(
        session=db_session, notification=notification, user=test_user
    )

    db_session.refresh(notification)
    assert notification.status.value == "sent"
    assert notification.recipient == test_user.email
    assert delivery.status.value == "success"
    assert "load_user_profile" in delivery.details["steps"]
    assert "generate_template" in delivery.details["steps"]


@pytest.mark.asyncio
async def test_graph_sms_send_fails_when_content_exceeds_160_chars(
    db_session, test_user
):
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

    delivery = await dispatch_notification(
        session=db_session, notification=notification, user=test_user
    )

    db_session.refresh(notification)
    assert notification.status.value == "failed"
    assert delivery.status.value == "failed"
    assert "160" in delivery.details["error"]


@pytest.mark.asyncio
async def test_graph_sms_send_succeeds_with_valid_phone(db_session, test_user):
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

    delivery = await dispatch_notification(
        session=db_session, notification=notification, user=test_user
    )

    db_session.refresh(notification)
    assert notification.status.value == "sent"
    assert delivery.details["phone_number"] == "+5491112345678"


@pytest.mark.asyncio
async def test_graph_push_send_fails_with_short_device_token(db_session, test_user):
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

    delivery = await dispatch_notification(
        session=db_session, notification=notification, user=test_user
    )

    db_session.refresh(notification)
    assert notification.status.value == "failed"
    assert delivery.details["error"] == "Invalid device token"


@pytest.mark.asyncio
async def test_graph_push_send_succeeds_with_valid_token(db_session, test_user):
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

    delivery = await dispatch_notification(
        session=db_session, notification=notification, user=test_user
    )

    db_session.refresh(notification)
    assert notification.status.value == "sent"
    assert delivery.details["payload"]["title"] == "Push"
    assert delivery.details["delivery_state"] == "delivered_simulated"


def test_graph_resolve_recipient_email_uses_user_email(db_session, test_user):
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


@pytest.mark.asyncio
async def test_graph_fails_when_channel_agent_not_registered(
    db_session, test_user, monkeypatch
):
    monkeypatch.setitem(CHANNEL_AGENTS, ChannelType.email, None)

    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Hola",
            content="Mensaje",
            channel=ChannelType.email,
        ),
    )

    delivery = await dispatch_notification(
        session=db_session, notification=notification, user=test_user
    )

    db_session.refresh(notification)
    assert notification.status.value == "failed"
    assert delivery.status.value == "failed"
    assert "No agent registered" in delivery.details["error"]
