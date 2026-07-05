import uuid

import pytest

from app.services.mcp.tools.get_user_profile import get_user_profile


@pytest.mark.asyncio
async def test_get_user_profile_returns_user_data(db_session, test_user, mcp_client):
    profile = await mcp_client.get_user_profile(test_user.id)

    assert profile.user_id == test_user.id
    assert profile.email == "mcp@example.com"
    assert profile.full_name == "MCP User"
    assert profile.is_active is True


@pytest.mark.asyncio
async def test_get_user_profile_tool_raises_for_missing_user(db_session):
    with pytest.raises(ValueError, match="User not found"):
        await get_user_profile(session=db_session, user_id=uuid.uuid4())
