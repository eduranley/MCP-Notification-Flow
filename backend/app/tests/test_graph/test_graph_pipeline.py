import pytest

from app.models import ChannelType, NotificationCreate
from app.models.notification import DeliveryStatus
from app.services.agents.base import AgentContext, AgentRunResult, BaseChannelAgent
from app.services.agents.registry import CHANNEL_AGENTS
from app.services.graph.notification_graph import notification_graph
from app.services.graph import dispatch_notification
from app import crud


class FakeAgent(BaseChannelAgent):
    channel = ChannelType.email
    validation_step_name = "fake_validate"

    async def validate(self, ctx: AgentContext) -> str | None:
        return None

    async def send(self, ctx: AgentContext) -> AgentRunResult:
        return AgentRunResult(
            status=DeliveryStatus.success,
            details={"ocp_marker": True},
            steps=["fake_validate", "fake_send"],
        )

    async def log(self, ctx, send_result, steps):
        return {"steps": steps, **send_result.details}


async def _collect_graph_node_updates(*, session, notification, user) -> list[str]:
    visited: list[str] = []
    async for chunk in notification_graph.astream(
        {
            "session": session,
            "notification": notification,
            "user": user,
        },
        stream_mode="updates",
    ):
        visited.extend(chunk.keys())
    return visited


@pytest.mark.asyncio
async def test_graph_executes_nodes_in_order_on_success(db_session, test_user):
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Hola",
            content="Mensaje",
            channel=ChannelType.email,
        ),
    )

    visited = await _collect_graph_node_updates(
        session=db_session,
        notification=notification,
        user=test_user,
    )

    assert visited == [
        "route_channel",
        "rag_enrich_content",
        "execute_channel_agent",
        "persist_log",
        "return_result",
    ]


@pytest.mark.asyncio
async def test_graph_executes_nodes_in_order_on_routing_error(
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

    visited = await _collect_graph_node_updates(
        session=db_session,
        notification=notification,
        user=test_user,
    )

    assert visited == ["route_channel", "persist_log", "return_result"]


@pytest.mark.asyncio
async def test_unregistered_channel_sets_routing_error_and_failed_delivery(
    db_session, test_user, monkeypatch
):
    monkeypatch.setitem(CHANNEL_AGENTS, ChannelType.push, None)

    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Push",
            content="Alerta",
            channel=ChannelType.push,
            recipient="a" * 32,
        ),
    )

    delivery = await dispatch_notification(
        session=db_session,
        notification=notification,
        user=test_user,
    )

    db_session.refresh(notification)
    assert notification.status.value == "failed"
    assert delivery.status.value == "failed"
    assert delivery.details["steps"] == ["route_channel"]
    assert "No agent registered" in delivery.details["error"]


@pytest.mark.asyncio
async def test_graph_agent_steps_reflect_pipeline_order(db_session, test_user):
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
        session=db_session,
        notification=notification,
        user=test_user,
    )

    assert delivery.details["steps"] == [
        "passthrough_content",
        "validate_recipient",
        "load_user_profile",
        "generate_template",
        "register_send",
    ]


@pytest.mark.asyncio
async def test_graph_ocp_uses_fake_agent_without_modifying_graph(
    db_session, test_user, monkeypatch
):
    monkeypatch.setitem(CHANNEL_AGENTS, ChannelType.email, FakeAgent())

    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="OCP",
            content="Prueba",
            channel=ChannelType.email,
        ),
    )

    delivery = await dispatch_notification(
        session=db_session,
        notification=notification,
        user=test_user,
    )

    assert delivery.status.value == "success"
    assert delivery.details["ocp_marker"] is True
    assert delivery.details["steps"] == ["fake_validate", "fake_send"]
