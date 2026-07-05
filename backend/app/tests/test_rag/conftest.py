import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.channel_config import UserChannelConfig  # noqa: F401
from app.models.notification import Notification, NotificationDelivery  # noqa: F401
from app.models.notification_embedding import EMBEDDING_DIMENSIONS, NotificationEmbedding
from app.models.user import Base
from app import crud
from app.models import ChannelType, NotificationCreate, UserCreate


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autocommit=False, autoflush=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def test_user(db_session):
    return crud.create_user(
        session=db_session,
        user_create=UserCreate(
            email="rag@example.com",
            password="secret123",
            full_name="RAG User",
        ),
    )


class FakeEmbedder:
    def __init__(self, *, base: float = 0.1) -> None:
        self._base = base
        self.queries: list[str] = []

    async def aembed_query(self, text: str) -> list[float]:
        self.queries.append(text)
        return [self._base] * EMBEDDING_DIMENSIONS


@pytest.fixture()
def fake_embedder():
    return FakeEmbedder()
