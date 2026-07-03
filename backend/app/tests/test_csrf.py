from app.core.config import settings
from tests.conftest import csrf_headers, login


def test_csrf_rejects_missing_header(client, test_user):
    login(client)

    response = client.post(f"{settings.API_V1_STR}/login/logout")

    assert response.status_code == 403
    assert response.json()["detail"] == "CSRF token missing"


def test_csrf_rejects_invalid_header(client, test_user):
    login(client)

    response = client.post(
        f"{settings.API_V1_STR}/login/logout",
        headers={"X-CSRF-Token": "invalid-token"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "CSRF token invalid"


def test_csrf_allows_valid_header(client, test_user):
    login(client)

    response = client.post(
        f"{settings.API_V1_STR}/login/logout",
        headers=csrf_headers(client),
    )

    assert response.status_code == 200


def test_login_access_token_is_csrf_exempt(client, test_user):
    response = client.post(
        f"{settings.API_V1_STR}/login/access-token",
        data={"username": "test@example.com", "password": "secret123"},
    )

    assert response.status_code == 200
