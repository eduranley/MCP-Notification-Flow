from datetime import datetime, timedelta, timezone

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


def _dispatch_notification(client, notification_id):
    return client.post(
        f"{settings.API_V1_STR}/notifications/{notification_id}/dispatch",
        headers=csrf_headers(client),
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


def test_dispatch_due_scheduled_notification(client, db_session, test_user):
    from app.models.notification import Notification, NotificationStatus

    scheduled_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    notification = Notification(
        user_id=test_user.id,
        title="Due",
        content="Lista para enviar",
        channel=ChannelType.email,
        status=NotificationStatus.pending,
        scheduled_at=scheduled_at,
    )
    db_session.add(notification)
    db_session.commit()
    db_session.refresh(notification)

    login(client)
    due_response = client.get(f"{settings.API_V1_STR}/notifications/due")
    assert due_response.status_code == 200
    due_data = due_response.json()
    assert due_data["count"] == 1
    assert due_data["data"][0]["id"] == str(notification.id)

    dispatch_response = _dispatch_notification(client, notification.id)
    assert dispatch_response.status_code == 200
    data = dispatch_response.json()
    assert data["status"] == "sent"
    assert data["latest_delivery"]["status"] == "success"


def test_dispatch_retries_failed_notification(client, test_user):
    login(client)

    create_response = _create_notification(
        client,
        {
            "title": "SMS",
            "content": "x" * 161,
            "channel": "sms",
            "recipient": "+5491112345678",
        },
    )
    notification_id = create_response.json()["id"]
    assert create_response.json()["status"] == "failed"

    dispatch_response = _dispatch_notification(client, notification_id)
    assert dispatch_response.status_code == 200
    data = dispatch_response.json()
    assert data["status"] == "failed"
    assert "160" in data["latest_delivery"]["details"]["error"]


def test_dispatch_rejects_already_sent_notification(client, test_user):
    login(client)

    create_response = _create_notification(
        client,
        {
            "title": "Enviada",
            "content": "Ya procesada",
            "channel": "email",
        },
    )
    notification_id = create_response.json()["id"]
    assert create_response.json()["status"] == "sent"

    dispatch_response = _dispatch_notification(client, notification_id)
    assert dispatch_response.status_code == 409


def test_list_notifications_filter_by_status_failed(client, test_user):
    login(client)

    _create_notification(
        client,
        {
            "title": "OK",
            "content": "Envío correcto",
            "channel": "email",
        },
    )
    _create_notification(
        client,
        {
            "title": "SMS",
            "content": "x" * 161,
            "channel": "sms",
            "recipient": "+5491112345678",
        },
    )

    response = client.get(
        f"{settings.API_V1_STR}/notifications/",
        params={"status": "failed"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    assert data["data"][0]["status"] == "failed"


def test_due_excludes_future_scheduled_notifications(client, test_user):
    login(client)

    scheduled_at = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    create_response = _create_notification(
        client,
        {
            "title": "Futura",
            "content": "Aún no vence",
            "channel": "email",
            "scheduled_at": scheduled_at,
        },
    )
    assert create_response.status_code == 200
    assert create_response.json()["status"] == "pending"

    due_response = client.get(f"{settings.API_V1_STR}/notifications/due")
    assert due_response.status_code == 200
    assert due_response.json()["count"] == 0


def test_due_excludes_notifications_without_scheduled_at(client, test_user):
    login(client)

    create_response = _create_notification(
        client,
        {
            "title": "Inmediata fallida",
            "content": "x" * 161,
            "channel": "sms",
            "recipient": "+5491112345678",
        },
    )
    assert create_response.json()["status"] == "failed"

    due_response = client.get(f"{settings.API_V1_STR}/notifications/due")
    assert due_response.status_code == 200
    assert due_response.json()["count"] == 0


def test_create_scheduled_notification_defers_dispatch(client, test_user):
    login(client)

    scheduled_at = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    response = _create_notification(
        client,
        {
            "title": "Diferida",
            "content": "Se enviará más tarde",
            "channel": "email",
            "scheduled_at": scheduled_at,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "pending"
    assert data["scheduled_at"] is not None
    assert data["latest_delivery"] is None


def test_create_scheduled_notification_rejects_past_scheduled_at(client, test_user):
    login(client)

    scheduled_at = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    response = _create_notification(
        client,
        {
            "title": "Pasada",
            "content": "No debería aceptarse",
            "channel": "email",
            "scheduled_at": scheduled_at,
        },
    )

    assert response.status_code == 422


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
