import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from app.models.notification import ChannelType
from app.services.rag.chain import (
    apply_channel_constraints,
    enrich_notification_content,
    generate_enriched_content,
)
from app.services.mcp.client import InProcessMCPClient
from app.services.rag.types import TemplateExample


@pytest.mark.asyncio
async def test_generate_enriched_content_with_fake_llm():
    llm = FakeListChatModel(
        responses=[
            '{"title": "Hola Ana", "content": "<p>Tu pedido #99 fue enviado.</p>"}'
        ]
    )

    generated = await generate_enriched_content(
        channel=ChannelType.email,
        title="Notificación",
        content="Mensaje",
        recipient_name="Ana",
        examples=[
            TemplateExample(
                title="Pedido enviado",
                content="Tu pedido fue despachado",
                score=0.9,
            )
        ],
        llm=llm,
    )

    assert generated.title == "Hola Ana"
    assert "pedido" in generated.content


def test_apply_channel_constraints_truncates_sms():
    generated = apply_channel_constraints(
        channel=ChannelType.sms,
        title="Alerta",
        content="x" * 200,
    )

    assert len(generated.content) == 160


@pytest.mark.asyncio
async def test_enrich_notification_content_passthrough_for_specific(
    db_session, test_user
):
    from app.models.notification import Notification, NotificationStatus

    notification = Notification(
        user_id=test_user.id,
        title="Factura #9912",
        content="Su factura #9912 por $500 vence mañana. Ingrese al portal para pagar.",
        channel=ChannelType.email,
        status=NotificationStatus.pending,
    )
    mcp = InProcessMCPClient(db_session)

    enriched, rag_step = await enrich_notification_content(
        db_session,
        notification,
        mcp_client=mcp,
    )

    assert enriched is None
    assert rag_step == "passthrough_content"


@pytest.mark.asyncio
async def test_enrich_notification_content_uses_rag_for_generic(
    db_session, test_user, fake_embedder, monkeypatch
):
    from app.models.notification import Notification, NotificationStatus

    monkeypatch.setattr("app.services.rag.chain.indexing_enabled", lambda: True)

    notification = Notification(
        user_id=test_user.id,
        title="Hola",
        content="Mensaje genérico",
        channel=ChannelType.sms,
        recipient="+5491112345678",
        status=NotificationStatus.pending,
    )
    mcp = InProcessMCPClient(db_session)
    llm = FakeListChatModel(
        responses=['{"title": "Hola", "content": "Tu código es 1234"}']
    )

    enriched, rag_step = await enrich_notification_content(
        db_session,
        notification,
        mcp_client=mcp,
        llm=llm,
        embedder=fake_embedder,
    )

    assert rag_step == "rag_enrich"
    assert enriched is not None
    assert enriched.source == "rag"
    assert len(enriched.content) <= 160
