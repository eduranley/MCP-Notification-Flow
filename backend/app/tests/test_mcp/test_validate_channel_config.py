import pytest

from app import crud
from app.models import ChannelType


@pytest.mark.asyncio
async def test_validate_channel_config_defaults_to_valid(mcp_client, test_user):
    result = await mcp_client.validate_channel_config(test_user.id, ChannelType.email)

    assert result.valid is True
    assert result.errors == []
    assert result.is_enabled is True
    assert result.channel == ChannelType.email


@pytest.mark.asyncio
async def test_validate_channel_config_rejects_disabled_channel(
    db_session, mcp_client, test_user
):
    crud.upsert_user_channel_config(
        session=db_session,
        user_id=test_user.id,
        channel=ChannelType.sms,
        is_enabled=False,
    )

    result = await mcp_client.validate_channel_config(test_user.id, ChannelType.sms)

    assert result.valid is False
    assert "channel_sms_disabled" in result.errors
    assert result.is_enabled is False


@pytest.mark.asyncio
async def test_validate_channel_config_user_not_found(mcp_client):
    import uuid

    result = await mcp_client.validate_channel_config(uuid.uuid4(), ChannelType.push)

    assert result.valid is False
    assert result.errors == ["user_not_found"]
