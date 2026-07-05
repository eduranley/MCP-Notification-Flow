import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.channel_config import UserChannelConfig  # noqa: F401
from app.models.notification import Notification, NotificationDelivery  # noqa: F401
from app.models.user import Base
from app import crud
from app.models import ChannelType, DeliveryStatus, NotificationCreate, UserCreate
from app.services.mcp.client import InProcessMCPClient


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
        user_create=UserCreate(email="mcp@example.com", password="secret123", full_name="MCP User"),
    )


@pytest.fixture()
def mcp_client(db_session):
    return InProcessMCPClient(db_session)


@pytest.fixture()
def sample_notification(db_session, test_user):
    return crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Test",
            content="Hello MCP",
            channel=ChannelType.email,
        ),
    )
