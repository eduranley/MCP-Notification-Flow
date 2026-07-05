import pytest

from app.models.notification import ChannelType, DeliveryStatus
from app.services.agents.base import AgentContext, BaseChannelAgent
from app.services.agents.email_agent import EmailAgent
from app.services.agents.registry import CHANNEL_AGENTS, get_agent


def test_get_agent_returns_email_agent():
    agent = get_agent(ChannelType.email)
    assert isinstance(agent, EmailAgent)


def test_get_agent_raises_for_unregistered_channel():
    class UnregisteredChannel:
        value = "unregistered"

    with pytest.raises(ValueError, match="No agent registered for channel"):
        get_agent(UnregisteredChannel())  # type: ignore[arg-type]


class FakeAgent(BaseChannelAgent):
    channel = ChannelType.email

    async def validate(self, ctx: AgentContext) -> str | None:
        return None

    async def send(self, ctx: AgentContext):
        from app.services.agents.base import AgentRunResult

        return AgentRunResult(
            status=DeliveryStatus.success,
            details={"fake": True},
            steps=["fake_send"],
        )

    async def log(self, ctx, send_result, steps):
        return {"steps": steps, "fake": True}


@pytest.mark.asyncio
async def test_registry_ocp_fake_agent(make_agent_context, monkeypatch):
    fake = FakeAgent()
    monkeypatch.setitem(CHANNEL_AGENTS, ChannelType.email, fake)

    agent = get_agent(ChannelType.email)
    ctx = make_agent_context(
        channel=ChannelType.email,
        recipient="user@example.com",
    )
    result = await agent.run(ctx)

    assert result.details.get("fake") is True
    assert result.details["steps"] == ["fake_send"]
