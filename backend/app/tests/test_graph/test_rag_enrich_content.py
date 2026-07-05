import pytest

from app.models import ChannelType, NotificationCreate
from app.services.graph.nodes.rag_enrich_content import rag_enrich_content
from app.services.mcp.client import InProcessMCPClient
from app import crud


@pytest.mark.asyncio
async def test_rag_enrich_content_node_passthrough_for_specific(db_session, test_user):
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Factura #100",
            content="Su factura #100 por $900 vence el lunes. Pague en el portal web.",
            channel=ChannelType.email,
        ),
    )
    mcp_client = InProcessMCPClient(db_session)

    result = await rag_enrich_content(
        {
            "session": db_session,
            "notification": notification,
            "user": test_user,
            "mcp_client": mcp_client,
            "recipient": test_user.email,
        }
    )

    assert result["enriched_content"] is None
    assert result["rag_step"] == "passthrough_content"


@pytest.mark.asyncio
async def test_rag_enrich_content_node_skips_on_routing_error(db_session, test_user):
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Hola",
            content="Mensaje",
            channel=ChannelType.email,
        ),
    )

    result = await rag_enrich_content(
        {
            "session": db_session,
            "notification": notification,
            "user": test_user,
            "routing_error": "channel_email_disabled",
        }
    )

    assert result == {}
