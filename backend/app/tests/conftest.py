import pytest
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
from app.models.notification import Notification, NotificationDelivery  # noqa: F401
from app.models.refresh_token import RefreshToken as RefreshTokenModel  # noqa: F401
from app.models.user import Base

TEST_SECRET_KEY = "test-secret-key-with-32-bytes-min!!"


@pytest.fixture(autouse=True)
def secure_secret_key(monkeypatch):
    monkeypatch.setattr(settings, "SECRET_KEY", TEST_SECRET_KEY)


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
def test_user(db_session):
    from app.models import UserCreate

    return crud.create_user(
        session=db_session,
        user_create=UserCreate(
            email="test@example.com",
            password="secret123",
        ),
    )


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
