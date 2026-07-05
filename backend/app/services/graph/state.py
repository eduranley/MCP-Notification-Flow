from typing import Any, TypedDict

from sqlalchemy.orm import Session

from app.models.notification import Notification, NotificationDelivery, NotificationStatus
from app.models.user import User
from app.services.agents.base import AgentRunResult
from app.services.rag.types import EnrichedContent
from app.services.mcp.schemas import ChannelLogEntry


class NotificationGraphState(TypedDict, total=False):
    """Shared state for the notification LangGraph pipeline."""

    # Inputs (provided when invoking the graph)
    session: Session
    notification: Notification
    user: User

    # route_channel
    recipient: str
    agent_key: str
    routing_error: str | None
    mcp_client: Any  # NotificationMCPClient — Any avoids LangGraph/Pydantic Protocol issues
    channel_history: list[ChannelLogEntry]

    # execute_channel_agent
    enriched_content: EnrichedContent | None
    rag_step: str | None
    agent_result: AgentRunResult | None
    execution_error: str | None

    # persist_log
    delivery: NotificationDelivery | None

    # return_result
    notification_status: NotificationStatus
