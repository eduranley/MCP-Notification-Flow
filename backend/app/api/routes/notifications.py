import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import joinedload
from starlette import status

from app import crud
from app.api.deps import CurrentUser, SessionDep
from app.core.config import settings
from app.models import (
    Message,
    NotificationCreate,
    NotificationDeliveryPublic,
    NotificationPublic,
    NotificationsPublic,
    NotificationUpdate,
)
from app.models.notification import Notification, NotificationStatus
from app.services.notification_dispatch import should_defer_dispatch as _should_defer_dispatch
from app.services.kafka import publish_notification_created, publish_notification_retry

from app.services.notification_sender import send_notification_async

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _kafka_dispatch_enabled() -> bool:
    return settings.KAFKA_ENABLED or settings.KAFKA_IN_MEMORY


def _notification_location(notification_id: uuid.UUID) -> str:
    return f"{settings.API_V1_STR}/notifications/{notification_id}"


def _latest_delivery(
    notification: Notification,
) -> NotificationDeliveryPublic | None:
    if not notification.deliveries:
        return None
    delivery = max(notification.deliveries, key=lambda item: item.sent_at)
    return NotificationDeliveryPublic.model_validate(delivery)


def _to_public(notification: Notification) -> NotificationPublic:
    data = NotificationPublic.model_validate(notification)
    return data.model_copy(update={"latest_delivery": _latest_delivery(notification)})


def _get_owned_notification(
    *, session: SessionDep, notification_id: uuid.UUID, current_user: CurrentUser
) -> Notification:
    notification = crud.get_notification(
        session=session,
        notification_id=notification_id,
        user_id=current_user.id,
    )
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    return notification


def _reload_notification(
    *, session: SessionDep, notification_id: uuid.UUID
) -> Notification:
    notification = session.scalar(
        select(Notification)
        .options(joinedload(Notification.deliveries))
        .where(Notification.id == notification_id)
    )
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    return notification


@router.get("/", response_model=NotificationsPublic)
def read_notifications(
    session: SessionDep,
    current_user: CurrentUser,
    skip: int = 0,
    limit: int = 100,
    status: NotificationStatus | None = None,
) -> Any:
    """List notifications owned by the current user."""
    notifications, count = crud.list_notifications(
        session=session,
        user_id=current_user.id,
        skip=skip,
        limit=limit,
        status=status,
    )
    return NotificationsPublic(
        data=[_to_public(n) for n in notifications],
        count=count,
    )


@router.get("/due", response_model=NotificationsPublic)
def read_due_notifications(
    session: SessionDep,
    current_user: CurrentUser,
    skip: int = 0,
    limit: int = 100,
) -> Any:
    """List scheduled notifications ready for dispatch."""
    notifications, count = crud.list_due_notifications(
        session=session,
        user_id=current_user.id,
        skip=skip,
        limit=limit,
    )
    return NotificationsPublic(
        data=[_to_public(n) for n in notifications],
        count=count,
    )


@router.post(
    "/",
    response_model=NotificationPublic,
    responses={status.HTTP_202_ACCEPTED: {"model": NotificationPublic}},
)
async def create_notification(
    *,
    response: Response,
    session: SessionDep,
    current_user: CurrentUser,
    notification_in: NotificationCreate,
) -> Any:
    """Create a notification and enqueue or dispatch it through the selected channel."""
    notification = crud.create_notification(
        session=session,
        user_id=current_user.id,
        notification_in=notification_in,
    )
    if _should_defer_dispatch(notification):
        return _to_public(notification)

    if _kafka_dispatch_enabled():
        await publish_notification_created(
            notification_id=notification.id,
            user_id=current_user.id,
        )
        response.status_code = status.HTTP_202_ACCEPTED
        response.headers["Location"] = _notification_location(notification.id)
        return _to_public(notification)

    await send_notification_async(
        session=session, notification=notification, user=current_user
    )
    notification = _reload_notification(
        session=session, notification_id=notification.id
    )
    return _to_public(notification)


@router.post(
    "/{notification_id}/dispatch",
    response_model=NotificationPublic,
    responses={status.HTTP_202_ACCEPTED: {"model": NotificationPublic}},
)
async def dispatch_notification(
    *,
    response: Response,
    notification_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> Any:
    """Enqueue or run dispatch for a pending or failed notification."""
    notification = _get_owned_notification(
        session=session,
        notification_id=notification_id,
        current_user=current_user,
    )
    if notification.status not in (
        NotificationStatus.pending,
        NotificationStatus.failed,
    ):
        raise HTTPException(
            status_code=409,
            detail="Notification cannot be dispatched in its current status",
        )

    if _kafka_dispatch_enabled():
        await publish_notification_retry(
            notification_id=notification.id,
            user_id=current_user.id,
            attempt=0,
        )
        response.status_code = status.HTTP_202_ACCEPTED
        response.headers["Location"] = _notification_location(notification.id)
        return _to_public(notification)

    await send_notification_async(
        session=session, notification=notification, user=current_user
    )
    notification = _reload_notification(
        session=session, notification_id=notification_id
    )
    return _to_public(notification)


@router.get("/{notification_id}", response_model=NotificationPublic)
def read_notification(
    notification_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> Any:
    """Get a notification owned by the current user."""
    notification = session.scalar(
        select(Notification)
        .options(joinedload(Notification.deliveries))
        .where(
            Notification.id == notification_id,
            Notification.user_id == current_user.id,
        )
    )
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    return _to_public(notification)


@router.patch("/{notification_id}", response_model=NotificationPublic)
def update_notification(
    *,
    notification_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
    notification_in: NotificationUpdate,
) -> Any:
    """Update title or content of an owned notification."""
    db_notification = _get_owned_notification(
        session=session,
        notification_id=notification_id,
        current_user=current_user,
    )
    if not notification_in.model_dump(exclude_unset=True):
        raise HTTPException(status_code=400, detail="No fields to update")

    db_notification = crud.update_notification(
        session=session,
        db_notification=db_notification,
        notification_in=notification_in,
    )
    notification = session.scalar(
        select(Notification)
        .options(joinedload(Notification.deliveries))
        .where(Notification.id == db_notification.id)
    )
    return _to_public(notification)


@router.delete("/{notification_id}", response_model=Message)
def delete_notification(
    notification_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> Any:
    """Delete an owned notification."""
    db_notification = _get_owned_notification(
        session=session,
        notification_id=notification_id,
        current_user=current_user,
    )
    crud.delete_notification(session=session, db_notification=db_notification)
    return Message(message="Notification deleted successfully")
