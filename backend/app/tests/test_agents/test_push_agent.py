import pytest

from app.models.notification import ChannelType, DeliveryStatus
from app.services.agents.push_agent import PushAgent


@pytest.mark.asyncio
async def test_push_agent_run_fails_with_short_device_token(make_agent_context):
    ctx = make_agent_context(
        channel=ChannelType.push,
        recipient="short",
        title="Push",
        content="Alerta",
    )

    result = await PushAgent().run(ctx)

    assert result.status == DeliveryStatus.failed
    assert result.error == "Invalid device token"


@pytest.mark.asyncio
async def test_push_agent_run_succeeds_with_valid_token(make_agent_context):
    token = "a" * 32
    ctx = make_agent_context(
        channel=ChannelType.push,
        recipient=token,
        title="Push",
        content="Alerta",
    )

    result = await PushAgent().run(ctx)

    assert result.status == DeliveryStatus.success
    assert result.details["payload"]["title"] == "Push"
    assert result.details["delivery_state"] == "delivered_simulated"
