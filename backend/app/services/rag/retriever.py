import math

from sqlalchemy.orm import Session

from app import crud
from app.core.config import settings
from app.models.notification import ChannelType
from app.services.rag.indexer import TextEmbedder, embed_notification_text
from app.services.rag.types import TemplateExample


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or not left:
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    norm_left = math.sqrt(sum(a * a for a in left))
    norm_right = math.sqrt(sum(b * b for b in right))
    if norm_left == 0 or norm_right == 0:
        return 0.0
    return dot / (norm_left * norm_right)


async def retrieve_similar_templates(
    session: Session,
    *,
    channel: ChannelType,
    query_text: str,
    k: int | None = None,
    embedder: TextEmbedder | None = None,
) -> list[TemplateExample]:
    limit = k or settings.RAG_SIMILARITY_K
    rows = crud.list_embeddings_by_channel(session=session, channel=channel)
    if not rows:
        return []

    query_vector = await embed_notification_text(query_text, embedder=embedder)
    scored = [
        (
            row,
            _cosine_similarity(query_vector, list(row.embedding)),
        )
        for row in rows
    ]
    scored.sort(key=lambda item: item[1], reverse=True)
    return [
        TemplateExample(title=row.title, content=row.content, score=score)
        for row, score in scored[:limit]
    ]
