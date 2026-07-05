import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.notification import ChannelType
from app.models.notification_embedding import NotificationEmbedding


def list_embeddings_by_channel(
    *, session: Session, channel: ChannelType, limit: int = 100
) -> list[NotificationEmbedding]:
    return list(
        session.scalars(
            select(NotificationEmbedding)
            .where(NotificationEmbedding.channel == channel)
            .order_by(NotificationEmbedding.created_at.desc())
            .limit(limit)
        ).all()
    )


def get_embedding_by_notification_id(
    *, session: Session, notification_id: uuid.UUID
) -> NotificationEmbedding | None:
    return session.scalars(
        select(NotificationEmbedding).where(
            NotificationEmbedding.notification_id == notification_id
        )
    ).first()


def upsert_notification_embedding(
    *,
    session: Session,
    notification_id: uuid.UUID,
    user_id: uuid.UUID,
    channel: ChannelType,
    title: str,
    content: str,
    embedding: list[float],
) -> NotificationEmbedding:
    row = get_embedding_by_notification_id(
        session=session, notification_id=notification_id
    )
    if row is None:
        row = NotificationEmbedding(
            notification_id=notification_id,
            user_id=user_id,
            channel=channel,
            title=title,
            content=content,
            embedding=embedding,
        )
        session.add(row)
    else:
        row.user_id = user_id
        row.channel = channel
        row.title = title
        row.content = content
        row.embedding = embedding
        session.add(row)
    session.commit()
    session.refresh(row)
    return row
