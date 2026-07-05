import pytest

from app.models.notification import ChannelType, DeliveryStatus
from app.services.agents.sms_agent import SMSAgent


@pytest.mark.asyncio
async def test_sms_agent_run_fails_when_content_exceeds_160_chars(make_agent_context):
    ctx = make_agent_context(
        channel=ChannelType.sms,
        recipient="+5491112345678",
        title="SMS",
        content="x" * 161,
    )

    result = await SMSAgent().run(ctx)

    assert result.status == DeliveryStatus.failed
    assert "160" in result.error


@pytest.mark.asyncio
async def test_sms_agent_run_succeeds_with_valid_phone(make_agent_context):
    ctx = make_agent_context(
        channel=ChannelType.sms,
        recipient="+5491112345678",
        title="SMS",
        content="Hola",
    )

    result = await SMSAgent().run(ctx)

    assert result.status == DeliveryStatus.success
    assert result.details["phone_number"] == "+5491112345678"


@pytest.mark.asyncio
async def test_sms_agent_send_fails_on_long_content(make_agent_context):
    ctx = make_agent_context(
        channel=ChannelType.sms,
        recipient="+5491112345678",
        content="x" * 161,
    )

    send_result = await SMSAgent().send(ctx)

    assert send_result.status == DeliveryStatus.failed
    assert "160" in send_result.error
