from app import crud
from app.models.notification import DeliveryStatus, NotificationDelivery, NotificationStatus
from app.services.graph.state import NotificationGraphState
from app.services.mcp import create_mcp_client


async def persist_log(state: NotificationGraphState) -> dict:
    session = state["session"]
    notification = state["notification"]
    routing_error = state.get("routing_error")
    execution_error = state.get("execution_error")
    agent_result = state.get("agent_result")
    mcp_client = state.get("mcp_client") or create_mcp_client(session)

    if routing_error:
        status = DeliveryStatus.failed
        details = {"error": routing_error, "steps": ["route_channel"]}
    elif execution_error:
        status = DeliveryStatus.failed
        details = {"error": execution_error, "steps": ["execute_channel_agent"]}
    elif agent_result is not None:
        status = agent_result.status
        details = dict(agent_result.details)
        if agent_result.error:
            details["error"] = agent_result.error
    else:
        status = DeliveryStatus.failed
        details = {"error": "Unknown delivery failure", "steps": []}

    log_result = await mcp_client.log_notification(
        notification_id=notification.id,
        channel=notification.channel,
        status=status,
        details=details,
    )
    delivery = session.get(NotificationDelivery, log_result.delivery_id)

    notification_status = (
        NotificationStatus.sent
        if status == DeliveryStatus.success
        else NotificationStatus.failed
    )
    crud.set_notification_status(
        session=session,
        db_notification=notification,
        status=notification_status,
    )

    if status == DeliveryStatus.success:
        from app.services.rag.indexer import index_notification

        await index_notification(session, notification)

    return {
        "delivery": delivery,
        "notification_status": notification_status,
    }
