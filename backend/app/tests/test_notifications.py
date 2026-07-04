from app.core.config import settings
from app import crud
from app.models import ChannelType, NotificationCreate, UserCreate
from tests.conftest import csrf_headers, login


def _create_notification(client, payload):
    return client.post(
        f"{settings.API_V1_STR}/notifications/",
        headers=csrf_headers(client),
        json=payload,
    )


def _foreign_notification(db_session):
    other = crud.create_user(
        session=db_session,
        user_create=UserCreate(email="other@example.com", password="secret123"),
    )
    return crud.create_notification(
        session=db_session,
        user_id=other.id,
        notification_in=NotificationCreate(
            title="Ajena",
            content="Privada",
            channel=ChannelType.email,
        ),
    )


def test_create_email_notification_sends_and_persists(client, test_user):
    login(client)

    response = _create_notification(
        client,
        {
            "title": "Bienvenida",
            "content": "Hola desde el sistema",
            "channel": "email",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "sent"
    assert data["recipient"] == test_user.email
    assert data["latest_delivery"]["status"] == "success"


def test_create_sms_fails_when_content_too_long(client, test_user):
    login(client)

    response = _create_notification(
        client,
        {
            "title": "SMS",
            "content": "x" * 161,
            "channel": "sms",
            "recipient": "+5491112345678",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "failed"
    assert "160" in data["latest_delivery"]["details"]["error"]


def test_create_push_requires_recipient_validation(client, test_user):
    login(client)

    response = client.post(
        f"{settings.API_V1_STR}/notifications/",
        headers=csrf_headers(client),
        json={
            "title": "Push",
            "content": "Alerta",
            "channel": "push",
        },
    )

    assert response.status_code == 422


def test_create_push_succeeds_with_valid_token(client, test_user):
    login(client)

    response = _create_notification(
        client,
        {
            "title": "Push",
            "content": "Alerta",
            "channel": "push",
            "recipient": "a" * 32,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "sent"
    assert data["latest_delivery"]["status"] == "success"
    assert data["latest_delivery"]["details"]["delivery_state"] == "delivered_simulated"


def test_get_notification_returns_detail(client, test_user):
    login(client)

    create_response = _create_notification(
        client,
        {
            "title": "Detalle",
            "content": "Contenido",
            "channel": "email",
        },
    )
    notification_id = create_response.json()["id"]

    response = client.get(
        f"{settings.API_V1_STR}/notifications/{notification_id}",
    )

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Detalle"
    assert data["latest_delivery"] is not None


def test_list_notifications_includes_latest_delivery(client, test_user):
    login(client)

    _create_notification(
        client,
        {
            "title": "SMS fallido",
            "content": "x" * 161,
            "channel": "sms",
            "recipient": "+5491112345678",
        },
    )

    response = client.get(f"{settings.API_V1_STR}/notifications/")

    assert response.status_code == 200
    item = response.json()["data"][0]
    assert item["latest_delivery"] is not None
    assert item["latest_delivery"]["status"] == "failed"
    assert "160" in item["latest_delivery"]["details"]["error"]


def test_list_notifications_returns_only_own(client, db_session, test_user):
    other = crud.create_user(
        session=db_session,
        user_create=UserCreate(email="other@example.com", password="secret123"),
    )
    crud.create_notification(
        session=db_session,
        user_id=other.id,
        notification_in=NotificationCreate(
            title="Ajena",
            content="No debe verse",
            channel=ChannelType.email,
        ),
    )
    crud.create_notification(
        session=db_session,
        user_id=test_user.id,
        notification_in=NotificationCreate(
            title="Propia",
            content="Debe verse",
            channel=ChannelType.email,
        ),
    )

    login(client)
    response = client.get(f"{settings.API_V1_STR}/notifications/")

    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    assert data["data"][0]["title"] == "Propia"


def test_update_and_delete_notification(client, test_user):
    login(client)

    create_response = _create_notification(
        client,
        {
            "title": "Original",
            "content": "Contenido",
            "channel": "email",
        },
    )
    notification_id = create_response.json()["id"]

    update_response = client.patch(
        f"{settings.API_V1_STR}/notifications/{notification_id}",
        headers=csrf_headers(client),
        json={"title": "Actualizado"},
    )
    assert update_response.status_code == 200
    assert update_response.json()["title"] == "Actualizado"

    delete_response = client.delete(
        f"{settings.API_V1_STR}/notifications/{notification_id}",
        headers=csrf_headers(client),
    )
    assert delete_response.status_code == 200

    get_response = client.get(
        f"{settings.API_V1_STR}/notifications/{notification_id}",
    )
    assert get_response.status_code == 404


def test_cannot_access_other_users_notification(client, db_session, test_user):
    foreign = _foreign_notification(db_session)

    login(client)
    response = client.get(
        f"{settings.API_V1_STR}/notifications/{foreign.id}",
    )

    assert response.status_code == 404


def test_cannot_update_other_users_notification(client, db_session, test_user):
    foreign = _foreign_notification(db_session)

    login(client)
    response = client.patch(
        f"{settings.API_V1_STR}/notifications/{foreign.id}",
        headers=csrf_headers(client),
        json={"title": "Hackeado"},
    )

    assert response.status_code == 404


def test_cannot_delete_other_users_notification(client, db_session, test_user):
    foreign = _foreign_notification(db_session)

    login(client)
    response = client.delete(
        f"{settings.API_V1_STR}/notifications/{foreign.id}",
        headers=csrf_headers(client),
    )

    assert response.status_code == 404


def test_notifications_require_authentication(client):
    response = client.get(f"{settings.API_V1_STR}/notifications/")
    assert response.status_code == 401


def test_create_notification_requires_csrf(client, test_user):
    login(client)

    response = client.post(
        f"{settings.API_V1_STR}/notifications/",
        json={
            "title": "Sin CSRF",
            "content": "Fallará",
            "channel": "email",
        },
    )

    assert response.status_code == 403


def test_update_notification_requires_csrf(client, test_user):
    login(client)

    create_response = _create_notification(
        client,
        {
            "title": "Original",
            "content": "Contenido",
            "channel": "email",
        },
    )
    notification_id = create_response.json()["id"]

    response = client.patch(
        f"{settings.API_V1_STR}/notifications/{notification_id}",
        json={"title": "Sin CSRF"},
    )

    assert response.status_code == 403


def test_delete_notification_requires_csrf(client, test_user):
    login(client)

    create_response = _create_notification(
        client,
        {
            "title": "Borrar",
            "content": "Contenido",
            "channel": "email",
        },
    )
    notification_id = create_response.json()["id"]

    response = client.delete(
        f"{settings.API_V1_STR}/notifications/{notification_id}",
    )

    assert response.status_code == 403
