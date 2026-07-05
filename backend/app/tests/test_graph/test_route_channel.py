import pytest

from app.models import ChannelType, DeliveryStatus, NotificationCreate
from app.services.graph.nodes.route_channel import route_channel
from app.services.mcp.client import InProcessMCPClient
from app import crud


@pytest.mark.asyncio
async def test_route_channel_sets_recipient_for_email(db_session, test_user):
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Hola",
            content="Mensaje",
            channel=ChannelType.email,
        ),
    )

    result = await route_channel(
        {
            "session": db_session,
            "notification": notification,
            "user": test_user,
        }
    )

    assert result["recipient"] == test_user.email
    assert result["agent_key"] == "email"
    assert result["routing_error"] is None
    assert notification.recipient == test_user.email
    assert isinstance(result["mcp_client"], InProcessMCPClient)
    assert result["channel_history"] == []


@pytest.mark.asyncio
async def test_route_channel_sets_routing_error_when_channel_disabled(
    db_session, test_user
):
    crud.upsert_user_channel_config(
        session=db_session,
        user_id=test_user.id,
        channel=ChannelType.email,
        is_enabled=False,
    )
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Hola",
            content="Mensaje",
            channel=ChannelType.email,
        ),
    )

    result = await route_channel(
        {
            "session": db_session,
            "notification": notification,
            "user": test_user,
        }
    )

    assert result["routing_error"] == "channel_email_disabled"
    assert isinstance(result["mcp_client"], InProcessMCPClient)


@pytest.mark.asyncio
async def test_route_channel_loads_channel_history(db_session, test_user):
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Previo",
            content="Mensaje anterior",
            channel=ChannelType.email,
        ),
    )
    mcp_client = InProcessMCPClient(db_session)
    await mcp_client.log_notification(
        notification_id=notification.id,
        channel=ChannelType.email,
        status=DeliveryStatus.success,
        details={"steps": ["register_send"]},
    )

    current = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Nuevo",
            content="Mensaje",
            channel=ChannelType.email,
        ),
    )

    result = await route_channel(
        {
            "session": db_session,
            "notification": current,
            "user": test_user,
        }
    )

    assert result["routing_error"] is None
    assert len(result["channel_history"]) == 1
    assert result["channel_history"][0].notification_id == notification.id


@pytest.mark.asyncio
async def test_route_channel_sets_routing_error_for_unregistered_agent(
    db_session, test_user, monkeypatch
):
    from app.services.agents import registry

    monkeypatch.setitem(registry.CHANNEL_AGENTS, ChannelType.sms, None)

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

    result = await route_channel(
        {
            "session": db_session,
            "notification": notification,
            "user": test_user,
        }
    )

    assert result["routing_error"] is not None
    assert "No agent registered" in result["routing_error"]
