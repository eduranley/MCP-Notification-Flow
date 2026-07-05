from app.core.config import settings

GENERIC_PATTERNS = (
    "notificación",
    "notificacion",
    "mensaje",
    "test",
    "hola",
    "notification",
)


def is_generic(title: str, content: str) -> bool:
    text = f"{title} {content}".lower()
    if len(content.strip()) < settings.RAG_GENERIC_MIN_CONTENT_LENGTH:
        return True
    return any(pattern in text for pattern in GENERIC_PATTERNS)
