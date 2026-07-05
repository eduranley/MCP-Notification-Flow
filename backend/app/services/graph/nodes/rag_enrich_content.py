from app.services.graph.state import NotificationGraphState
from app.services.rag.chain import enrich_notification_content


async def rag_enrich_content(state: NotificationGraphState) -> dict:
    if state.get("routing_error"):
        return {}

    session = state["session"]
    notification = state["notification"]
    mcp_client = state["mcp_client"]

    enriched_content, rag_step = await enrich_notification_content(
        session,
        notification,
        mcp_client=mcp_client,
    )

    return {
        "enriched_content": enriched_content,
        "rag_step": rag_step,
    }
