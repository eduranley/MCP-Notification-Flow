"""RAG configuration helpers."""

from sqlalchemy.orm import Session

from app.core.config import settings


def vector_search_supported(session: Session) -> bool:
    """Full pgvector similarity search requires PostgreSQL."""
    return session.get_bind().dialect.name == "postgresql"


def indexing_enabled() -> bool:
    return settings.RAG_ENABLED and bool(settings.OPENAI_API_KEY)
