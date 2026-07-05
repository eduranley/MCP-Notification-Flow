import pytest

from app import crud
from app.models import ChannelType, NotificationCreate
from app.models.notification_embedding import EMBEDDING_DIMENSIONS
from app.services.rag.retriever import retrieve_similar_templates


def _basis_vector(index: int = 0) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[index] = 1.0
    return vector


@pytest.mark.asyncio
async def test_retriever_ranks_by_similarity(db_session, test_user, fake_embedder):
    first = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Bienvenida email",
            content="Gracias por registrarte en la plataforma",
            channel=ChannelType.email,
        ),
    )
    second = crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Reset password",
            content="Use this link to reset your password",
            channel=ChannelType.email,
        ),
    )

    crud.upsert_notification_embedding(
        session=db_session,
        notification_id=first.id,
        user_id=test_user.id,
        channel=ChannelType.email,
        title=first.title,
        content=first.content,
        embedding=_basis_vector(0),
    )
    crud.upsert_notification_embedding(
        session=db_session,
        notification_id=second.id,
        user_id=test_user.id,
        channel=ChannelType.email,
        title=second.title,
        content=second.content,
        embedding=_basis_vector(1),
    )

    class QueryEmbedder:
        async def aembed_query(self, text: str) -> list[float]:
            return _basis_vector(0)

    results = await retrieve_similar_templates(
        db_session,
        channel=ChannelType.email,
        query_text="welcome new user",
        k=1,
        embedder=QueryEmbedder(),
    )

    assert len(results) == 1
    assert results[0].title == "Bienvenida email"
    assert results[0].score == pytest.approx(1.0)
