import pytest
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.api.routes.login import router as login_router
from app.api.routes.notifications import router as notifications_router
from app.api.routes.users import router as users_router
from app.core.config import settings
from app.core.cookies import CSRF_TOKEN_COOKIE
from app import crud
from app.middleware.csrf import CSRFMiddleware
from app.models import RefreshToken
from app.models.channel_config import UserChannelConfig  # noqa: F401
from app.models.notification_embedding import NotificationEmbedding  # noqa: F401
from app.models.notification import Notification, NotificationDelivery  # noqa: F401
from app.models.refresh_token import RefreshToken as RefreshTokenModel  # noqa: F401
from app.models.user import Base

TEST_SECRET_KEY = "test-secret-key-with-32-bytes-min!!"


@pytest.fixture(autouse=True)
def secure_secret_key(monkeypatch):
    monkeypatch.setattr(settings, "SECRET_KEY", TEST_SECRET_KEY)


@pytest.fixture(autouse=True)
def kafka_disabled(monkeypatch):
    monkeypatch.setattr(settings, "KAFKA_ENABLED", False)
    monkeypatch.setattr(settings, "KAFKA_IN_MEMORY", False)


@pytest.fixture(autouse=True)
def use_passlib_for_auth(monkeypatch):
    from passlib.context import CryptContext

    from app.core import security

    bcrypt = CryptContext(schemes=["bcrypt"], deprecated="auto")

    def verify_password(plain_password: str, hashed_password: str):
        valid = bcrypt.verify(plain_password, hashed_password)
        return valid, None

    def get_password_hash(password: str) -> str:
        return bcrypt.hash(password)

    monkeypatch.setattr(security, "verify_password", verify_password)
    monkeypatch.setattr(security, "get_password_hash", get_password_hash)
    monkeypatch.setattr("app.crud.user.verify_password", verify_password)
    monkeypatch.setattr("app.crud.user.get_password_hash", get_password_hash)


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
def client(db_session):
    app = FastAPI()
    app.include_router(login_router, prefix=settings.API_V1_STR)
    app.include_router(users_router, prefix=settings.API_V1_STR)
    app.include_router(notifications_router, prefix=settings.API_V1_STR)
    app.add_middleware(CSRFMiddleware)

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture()
def kafka_client(db_session, monkeypatch):
    from app.api.routes.internal_kafka import router as internal_kafka_router
    from app.api.routes.login import router as login_router
    from app.api.routes.notifications import router as notifications_router
    from app.api.routes.users import router as users_router
    from app.services.kafka import init_messaging, reset_messaging, shutdown_messaging

    monkeypatch.setattr(settings, "KAFKA_IN_MEMORY", True)
    reset_messaging()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await init_messaging()
        try:
            yield
        finally:
            await shutdown_messaging()
            reset_messaging()

    app = FastAPI(lifespan=lifespan)
    app.include_router(login_router, prefix=settings.API_V1_STR)
    app.include_router(users_router, prefix=settings.API_V1_STR)
    app.include_router(notifications_router, prefix=settings.API_V1_STR)
    app.include_router(internal_kafka_router, prefix=settings.API_V1_STR)
    app.add_middleware(CSRFMiddleware)

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture()
def test_user(db_session):
    from passlib.context import CryptContext
    from app.models.user import User

    bcrypt = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = User(
        email="test@example.com",
        hashed_password=bcrypt.hash("secret123"),
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def login(client, email="test@example.com", password="secret123"):
    return client.post(
        f"{settings.API_V1_STR}/login/access-token",
        data={"username": email, "password": password},
    )


def csrf_headers(client):
    token = client.cookies.get(CSRF_TOKEN_COOKIE)
    return {"X-CSRF-Token": token} if token else {}


def active_refresh_tokens(db_session, user_id):
    return db_session.scalars(
        select(RefreshToken).where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
        )
    ).all()


@pytest.fixture()
def kafka_test_user(db_session):
    from passlib.context import CryptContext
    from app.models.user import User

    bcrypt = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = User(
        email="test@example.com",
        hashed_password=bcrypt.hash("secret123"),
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def patched_worker_session(db_session, monkeypatch):
    from sqlalchemy.orm import sessionmaker

    session_factory = sessionmaker(bind=db_session.get_bind())
    monkeypatch.setattr(
        "app.services.kafka.handlers.dispatch.SessionLocal",
        session_factory,
    )


@pytest.fixture()
def kafka_authenticated_client(kafka_client, kafka_test_user):
    from app.api.deps import get_current_user

    kafka_client.app.dependency_overrides[get_current_user] = (
        lambda: kafka_test_user
    )
    csrf_token = "kafka-test-csrf-token"
    kafka_client.cookies.set(CSRF_TOKEN_COOKIE, csrf_token)
    return kafka_client, {"X-CSRF-Token": csrf_token}


@pytest.fixture()
async def kafka_worker_runner(patched_worker_session, kafka_authenticated_client):
    import asyncio

    from app.services.kafka import get_messaging
    from app.services.kafka.consumer import run_dispatch_consumer_loop
    from app.services.kafka.handlers.dispatch import handle_dispatch_event

    backend = get_messaging()
    consumer_task = asyncio.create_task(
        run_dispatch_consumer_loop(handle_dispatch_event)
    )
    yield consumer_task
    await backend.stop()
    if not consumer_task.done():
        consumer_task.cancel()
        try:
            await consumer_task
        except asyncio.CancelledError:
            pass
