import pytest

from app.models.notification import ChannelType, DeliveryStatus
from app.services.agents.email_agent import EmailAgent
from tests.test_agents.fake_mcp import FakeMCPClient


@pytest.mark.asyncio
async def test_email_agent_run_succeeds_with_valid_recipient(make_agent_context):
    ctx = make_agent_context(
        channel=ChannelType.email,
        recipient="user@example.com",
        title="Hola",
        content="Mensaje de prueba",
    )

    result = await EmailAgent().run(ctx)

    assert result.status == DeliveryStatus.success
    assert result.details["steps"] == [
        "validate_recipient",
        "load_user_profile",
        "generate_template",
        "register_send",
    ]
    assert result.details["recipient"] == "user@example.com"
    assert result.details["recipient_name"] == "Test User"
    assert "Hi Test User" in result.details["template_preview"]


@pytest.mark.asyncio
async def test_email_agent_fails_when_channel_config_invalid(make_agent_context, user_id):
    invalid_mcp = FakeMCPClient(
        user_id=user_id,
        config_valid=False,
        config_errors=["channel_email_disabled"],
    )
    ctx = make_agent_context(
        channel=ChannelType.email,
        recipient="user@example.com",
        mcp=invalid_mcp,
    )

    result = await EmailAgent().run(ctx)

    assert result.status == DeliveryStatus.failed
    assert result.error == "channel_email_disabled"
    assert result.details["steps"] == ["validate_channel_config"]


@pytest.mark.asyncio
async def test_email_agent_validate_rejects_invalid_email(make_agent_context):
    ctx = make_agent_context(
        channel=ChannelType.email,
        recipient="not-an-email",
    )

    error = await EmailAgent().validate(ctx)

    assert error == "Invalid email recipient format"


@pytest.mark.asyncio
async def test_email_agent_run_fails_with_invalid_email(make_agent_context):
    ctx = make_agent_context(
        channel=ChannelType.email,
        recipient="not-an-email",
    )

    result = await EmailAgent().run(ctx)

    assert result.status == DeliveryStatus.failed
    assert result.error == "Invalid email recipient format"
    assert result.details["steps"] == ["validate_recipient"]
