from app.core.config import settings
from app.core import security
from app import crud
from app.models import RefreshToken
from sqlalchemy import select
from tests.conftest import active_refresh_tokens, csrf_headers, login


def test_login_sets_cookies_and_persists_refresh_token(client, db_session, test_user):
    response = login(client)

    assert response.status_code == 200
    assert response.json()["email"] == test_user.email
    assert "access_token" in response.cookies
    assert "refresh_token" in response.cookies
    assert "csrf_token" in response.cookies
    assert "access_token" not in response.json()

    tokens = db_session.scalars(select(RefreshToken)).all()
    assert len(tokens) == 1
    assert tokens[0].user_id == test_user.id


def test_refresh_rotates_token(client, db_session, test_user):
    login(client)
    old_refresh = client.cookies.get("refresh_token")
    old_hash = security.hash_token(old_refresh)

    response = client.post(
        f"{settings.API_V1_STR}/login/refresh",
        headers=csrf_headers(client),
    )

    assert response.status_code == 200
    assert client.cookies.get("refresh_token") != old_refresh

    old_record = crud.get_refresh_token_by_hash(
        session=db_session, token_hash=old_hash
    )
    assert old_record.revoked_at is not None


def test_reused_revoked_refresh_revokes_all_sessions(client, db_session, test_user):
    login(client)
    stolen_refresh = client.cookies.get("refresh_token")

    response = client.post(
        f"{settings.API_V1_STR}/login/refresh",
        headers=csrf_headers(client),
    )
    assert response.status_code == 200

    client.cookies.set("refresh_token", stolen_refresh)
    reuse = client.post(
        f"{settings.API_V1_STR}/login/refresh",
        headers=csrf_headers(client),
    )
    assert reuse.status_code == 401

    active = active_refresh_tokens(db_session, test_user.id)
    assert active == []


def test_logout_revokes_refresh_token(client, db_session, test_user):
    login(client)
    refresh_cookie = client.cookies.get("refresh_token")

    response = client.post(
        f"{settings.API_V1_STR}/login/logout",
        headers=csrf_headers(client),
    )
    assert response.status_code == 200

    db_token = crud.get_refresh_token_by_hash(
        session=db_session,
        token_hash=security.hash_token(refresh_cookie),
    )
    assert db_token.revoked_at is not None


def test_test_token_with_access_cookie(client, test_user):
    login(client)

    response = client.post(
        f"{settings.API_V1_STR}/login/test-token",
        headers=csrf_headers(client),
    )

    assert response.status_code == 200
    assert response.json()["email"] == test_user.email
