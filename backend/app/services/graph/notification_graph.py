from sqlalchemy.orm import Session

from langgraph.graph import END, StateGraph

from app.models.notification import Notification, NotificationDelivery
from app.models.user import User
from app.services.graph.nodes import (
    execute_channel_agent,
    persist_log,
    rag_enrich_content,
    return_result,
    route_channel,
)
from app.services.graph.state import NotificationGraphState


def _route_after_channel(state: NotificationGraphState) -> str:
    if state.get("routing_error"):
        return "persist_log"
    return "rag_enrich_content"


def build_notification_graph():
    graph = StateGraph(NotificationGraphState)

    graph.add_node("route_channel", route_channel)
    graph.add_node("rag_enrich_content", rag_enrich_content)
    graph.add_node("execute_channel_agent", execute_channel_agent)
    graph.add_node("persist_log", persist_log)
    graph.add_node("return_result", return_result)

    graph.set_entry_point("route_channel")
    graph.add_conditional_edges(
        "route_channel",
        _route_after_channel,
        {
            "persist_log": "persist_log",
            "rag_enrich_content": "rag_enrich_content",
        },
    )
    graph.add_edge("rag_enrich_content", "execute_channel_agent")
    graph.add_edge("execute_channel_agent", "persist_log")
    graph.add_edge("persist_log", "return_result")
    graph.add_edge("return_result", END)

    return graph.compile()


notification_graph = build_notification_graph()


async def dispatch_notification(
    *,
    session: Session,
    notification: Notification,
    user: User,
) -> NotificationDelivery:
    final_state = await notification_graph.ainvoke(
        {
            "session": session,
            "notification": notification,
            "user": user,
        }
    )
    return final_state["delivery"]
