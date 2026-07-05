import pytest
from sqlalchemy import func, select

from app import crud
from app.models import ChannelType, NotificationCreate, NotificationStatus
from app.models.notification_embedding import NotificationEmbedding
from app.services.rag.config import indexing_enabled, vector_search_supported
from app.services.rag.indexer import (
    backfill_sent_notifications,
    index_notification,
)


@pytest.mark.asyncio
async def test_index_notification_skips_without_api_key(db_session, test_user):
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Hola",
            content="Mensaje",
            channel=ChannelType.email,
        ),
    )

    indexed = await index_notification(db_session, notification)

    assert indexed is False
    assert indexing_enabled() is False


@pytest.mark.asyncio
async def test_index_notification_stores_embedding(
    db_session, test_user, fake_embedder
):
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Hola",
            content="Mensaje de prueba",
            channel=ChannelType.email,
        ),
    )

    indexed = await index_notification(
        db_session, notification, embedder=fake_embedder
    )

    assert indexed is True
    assert fake_embedder.queries == ["Hola\nMensaje de prueba"]

    row = crud.get_embedding_by_notification_id(
        session=db_session, notification_id=notification.id
    )
    assert row is not None
    assert row.channel == ChannelType.email
    assert row.title == "Hola"
    assert len(row.embedding) == 1536


@pytest.mark.asyncio
async def test_index_notification_upserts_existing_row(
    db_session, test_user, fake_embedder
):
    notification = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Original",
            content="Contenido",
            channel=ChannelType.sms,
            recipient="+5491112345678",
        ),
    )

    await index_notification(db_session, notification, embedder=fake_embedder)
    fake_embedder._base = 0.9
    notification.title = "Actualizado"
    notification.content = "Nuevo contenido"

    await index_notification(db_session, notification, embedder=fake_embedder)

    count = db_session.scalar(select(func.count()).select_from(NotificationEmbedding))
    row = crud.get_embedding_by_notification_id(
        session=db_session, notification_id=notification.id
    )
    assert count == 1
    assert row is not None
    assert row.title == "Actualizado"
    assert row.embedding[0] == pytest.approx(0.9)


@pytest.mark.asyncio
async def test_backfill_indexes_only_sent_without_embedding(
    db_session, test_user, fake_embedder
):
    sent = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Enviada",
            content="OK",
            channel=ChannelType.email,
        ),
    )
    crud.set_notification_status(
        session=db_session, db_notification=sent, status=NotificationStatus.sent
    )

    pending = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Pendiente",
            content="Wait",
            channel=ChannelType.email,
        ),
    )

    count = await backfill_sent_notifications(
        db_session, embedder=fake_embedder
    )

    assert count == 1
    assert (
        crud.get_embedding_by_notification_id(
            session=db_session, notification_id=sent.id
        )
        is not None
    )
    assert (
        crud.get_embedding_by_notification_id(
            session=db_session, notification_id=pending.id
        )
        is None
    )


def test_vector_search_supported_false_on_sqlite(db_session):
    assert vector_search_supported(db_session) is False
