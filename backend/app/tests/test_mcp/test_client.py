import pytest

from app.services.mcp.server import build_notification_mcp_server


def test_build_notification_mcp_server_registers_four_tools():
    server = build_notification_mcp_server()

    import anyio

    async def _list_tools():
        return await server.list_tools()

    tools = anyio.run(_list_tools)
    names = {tool.name for tool in tools}

    assert names == {
        "get_user_profile_tool",
        "validate_channel_config_tool",
        "log_notification_tool",
        "get_channel_history_tool",
    }


@pytest.mark.asyncio
async def test_in_process_client_matches_tool_handler(db_session, test_user, mcp_client):
    from app.services.mcp.tools.get_user_profile import get_user_profile

    direct = await get_user_profile(session=db_session, user_id=test_user.id)
    via_client = await mcp_client.get_user_profile(test_user.id)

    assert direct == via_client
