from app.core.config import settings
from app.models.notification_embedding import EMBEDDING_DIMENSIONS


def get_embedder():
    if not settings.OPENAI_API_KEY:
        return None
    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(
        model=settings.RAG_EMBEDDING_MODEL,
        dimensions=EMBEDDING_DIMENSIONS,
        api_key=settings.OPENAI_API_KEY,
    )
