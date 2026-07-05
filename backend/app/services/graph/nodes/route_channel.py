from app.core.config import settings
from app.models.notification import ChannelType
from app.services.agents.registry import get_agent
from app.services.graph.rate_limit import exceeds_retry_limit
from app.services.graph.routing import resolve_recipient
from app.services.graph.state import NotificationGraphState
from app.services.mcp import create_mcp_client


async def route_channel(state: NotificationGraphState) -> dict:
    session = state["session"]
    notification = state["notification"]
    user = state["user"]

    recipient = resolve_recipient(notification=notification, user=user)

    if notification.channel == ChannelType.email:
        notification.recipient = recipient
        session.add(notification)
        session.flush()

    mcp_client = create_mcp_client(session)
    channel_history = await mcp_client.get_channel_history(
        user.id,
        notification.channel,
        window_minutes=settings.RATE_LIMIT_WINDOW_MINUTES,
        limit=20,
    )

    if exceeds_retry_limit(channel_history):
        return {
            "recipient": recipient,
            "agent_key": notification.channel.value,
            "routing_error": "max_retries_exceeded",
            "mcp_client": mcp_client,
            "channel_history": channel_history,
        }

    config = await mcp_client.validate_channel_config(user.id, notification.channel)
    if not config.valid:
        return {
            "recipient": recipient,
            "agent_key": notification.channel.value,
            "routing_error": ", ".join(config.errors),
            "mcp_client": mcp_client,
            "channel_history": channel_history,
        }

    try:
        get_agent(notification.channel)
    except ValueError as exc:
        return {
            "recipient": recipient,
            "agent_key": notification.channel.value,
            "routing_error": str(exc),
            "mcp_client": mcp_client,
            "channel_history": channel_history,
        }

    return {
        "recipient": recipient,
        "agent_key": notification.channel.value,
        "routing_error": None,
        "mcp_client": mcp_client,
        "channel_history": channel_history,
    }
