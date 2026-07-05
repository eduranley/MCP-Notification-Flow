from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import crud
from app.models.notification import Notification, NotificationStatus
from app.models.notification_embedding import EMBEDDING_DIMENSIONS
from app.services.rag.config import indexing_enabled, vector_search_supported
from app.services.rag.embeddings import get_embedder


class TextEmbedder(Protocol):
    async def aembed_query(self, text: str) -> list[float]: ...


def _embedding_document(*, title: str, content: str) -> str:
    return f"{title.strip()}\n{content.strip()}"


async def embed_notification_text(
    text: str, *, embedder: TextEmbedder | None = None
) -> list[float]:
    client = embedder or get_embedder()
    if client is None:
        raise RuntimeError("No embedder configured (OPENAI_API_KEY required)")
    vector = await client.aembed_query(text)
    if len(vector) != EMBEDDING_DIMENSIONS:
        raise ValueError(
            f"Expected embedding dimension {EMBEDDING_DIMENSIONS}, got {len(vector)}"
        )
    return vector


async def index_notification(
    session: Session,
    notification: Notification,
    *,
    embedder: TextEmbedder | None = None,
) -> bool:
    """Embed and upsert a notification. Returns True when stored."""
    if not indexing_enabled() and embedder is None:
        return False

    document = _embedding_document(
        title=notification.title, content=notification.content
    )
    vector = await embed_notification_text(document, embedder=embedder)

    crud.upsert_notification_embedding(
        session=session,
        notification_id=notification.id,
        user_id=notification.user_id,
        channel=notification.channel,
        title=notification.title,
        content=notification.content,
        embedding=vector,
    )
    return True


def indexing_available(session: Session) -> bool:
    """Whether embeddings can be stored (always) vs searched (Postgres only)."""
    return indexing_enabled() or vector_search_supported(session)


async def backfill_sent_notifications(
    session: Session,
    *,
    embedder: TextEmbedder | None = None,
    limit: int | None = None,
) -> int:
    """One-shot index of historical sent notifications missing embeddings."""
    if not indexing_enabled() and embedder is None:
        return 0

    stmt = (
        select(Notification)
        .where(Notification.status == NotificationStatus.sent)
        .order_by(Notification.created_at.asc())
    )
    if limit is not None:
        stmt = stmt.limit(limit)

    indexed = 0
    for notification in session.scalars(stmt).all():
        existing = crud.get_embedding_by_notification_id(
            session=session, notification_id=notification.id
        )
        if existing is not None:
            continue
        if await index_notification(session, notification, embedder=embedder):
            indexed += 1
    return indexed
