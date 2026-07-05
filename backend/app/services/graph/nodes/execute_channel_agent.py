from app.services.agents.base import AgentContext
from app.services.agents.registry import get_agent
from app.services.graph.state import NotificationGraphState


async def execute_channel_agent(state: NotificationGraphState) -> dict:
    if state.get("routing_error"):
        return {}

    notification = state["notification"]
    agent = get_agent(notification.channel)
    ctx = AgentContext(
        notification=notification,
        recipient=state["recipient"],
        user_id=state["user"].id,
        mcp=state["mcp_client"],
        enriched_content=state.get("enriched_content"),
        rag_step=state.get("rag_step"),
    )

    try:
        agent_result = await agent.run(ctx)
    except Exception as exc:
        return {"agent_result": None, "execution_error": str(exc)}

    return {"agent_result": agent_result, "execution_error": None}
