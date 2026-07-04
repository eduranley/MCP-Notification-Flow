from app.core.config import settings
from tests.conftest import csrf_headers, login


def test_signup_creates_user(client):
    response = client.post(
        f"{settings.API_V1_STR}/users/signup",
        json={
            "email": "newuser@example.com",
            "password": "secret123",
            "full_name": "New User",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "newuser@example.com"
    assert data["full_name"] == "New User"
    assert data["is_active"] is True
    assert "id" in data


def test_signup_rejects_duplicate_email(client, test_user):
    response = client.post(
        f"{settings.API_V1_STR}/users/signup",
        json={
            "email": test_user.email,
            "password": "otherpass456",
        },
    )

    assert response.status_code == 400
    assert "already exists" in response.json()["detail"]


def test_read_user_me_authenticated(client, test_user):
    login(client)

    response = client.get(f"{settings.API_V1_STR}/users/me")

    assert response.status_code == 200
    assert response.json()["email"] == test_user.email


def test_read_user_me_unauthenticated(client):
    response = client.get(f"{settings.API_V1_STR}/users/me")

    assert response.status_code == 401


def test_update_password_me_success(client, test_user):
    login(client)

    response = client.patch(
        f"{settings.API_V1_STR}/users/me/password",
        headers=csrf_headers(client),
        json={
            "current_password": "secret123",
            "new_password": "newsecret456",
        },
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Password updated successfully"

    client.cookies.clear()
    login_response = login(client, password="newsecret456")
    assert login_response.status_code == 200


def test_update_password_me_incorrect_current(client, test_user):
    login(client)

    response = client.patch(
        f"{settings.API_V1_STR}/users/me/password",
        headers=csrf_headers(client),
        json={
            "current_password": "wrongpassword",
            "new_password": "newsecret456",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Incorrect password"
