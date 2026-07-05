"""MCP server exposing notification context tools (stdio transport)."""

from __future__ import annotations

import uuid
from typing import Any, Callable

from mcp.server.fastmcp import FastMCP
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.models.notification import ChannelType, DeliveryStatus
from app.services.mcp.tools.get_channel_history import get_channel_history
from app.services.mcp.tools.get_user_profile import get_user_profile
from app.services.mcp.tools.log_notification import log_notification
from app.services.mcp.tools.validate_channel_config import validate_channel_config

SessionFactory = Callable[[], Session]


def build_notification_mcp_server(
    session_factory: SessionFactory | None = None,
) -> FastMCP:
    factory = session_factory or SessionLocal
    mcp = FastMCP(
        "notification-system",
        instructions=(
            "Context tools for the notification delivery pipeline: "
            "user profiles, channel configuration, delivery logs, and history."
        ),
    )

    @mcp.tool(description="User data for personalizing notification delivery.")
    async def get_user_profile_tool(user_id: str) -> dict[str, Any]:
        session = factory()
        try:
            profile = await get_user_profile(session=session, user_id=uuid.UUID(user_id))
            return profile.model_dump(mode="json")
        finally:
            session.close()

    @mcp.tool(description="Verify channel credentials and configuration for a user.")
    async def validate_channel_config_tool(user_id: str, channel: str) -> dict[str, Any]:
        session = factory()
        try:
            result = await validate_channel_config(
                session=session,
                user_id=uuid.UUID(user_id),
                channel=ChannelType(channel),
            )
            return result.model_dump(mode="json")
        finally:
            session.close()

    @mcp.tool(description="Persist a notification delivery result in channel logs.")
    async def log_notification_tool(
        notification_id: str,
        channel: str,
        status: str,
        details: dict[str, Any],
    ) -> dict[str, Any]:
        session = factory()
        try:
            result = await log_notification(
                session=session,
                notification_id=uuid.UUID(notification_id),
                channel=ChannelType(channel),
                status=DeliveryStatus(status),
                details=details,
            )
            return result.model_dump(mode="json")
        finally:
            session.close()

    @mcp.tool(
        description="Delivery history for a user/channel (rate limiting and retry logic)."
    )
    async def get_channel_history_tool(
        user_id: str,
        channel: str,
        window_minutes: int | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        session = factory()
        try:
            entries = await get_channel_history(
                session=session,
                user_id=uuid.UUID(user_id),
                channel=ChannelType(channel),
                window_minutes=window_minutes,
                limit=limit,
            )
            return [entry.model_dump(mode="json") for entry in entries]
        finally:
            session.close()

    return mcp


notification_mcp_server = build_notification_mcp_server()


def main() -> None:
    notification_mcp_server.run(transport="stdio")


if __name__ == "__main__":
    main()
