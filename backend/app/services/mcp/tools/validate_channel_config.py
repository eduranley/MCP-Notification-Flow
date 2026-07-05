import uuid

from sqlalchemy.orm import Session

from app import crud
from app.core.config import settings
from app.models.notification import ChannelType
from app.services.mcp.schemas import ConfigValidation


async def validate_channel_config(
    *, session: Session, user_id: uuid.UUID, channel: ChannelType
) -> ConfigValidation:
    user = crud.get_user_by_id(session=session, user_id=user_id)
    if user is None:
        return ConfigValidation(
            valid=False,
            errors=["user_not_found"],
            channel=channel,
            is_enabled=False,
        )

    if not user.is_active:
        return ConfigValidation(
            valid=False,
            errors=["user_inactive"],
            channel=channel,
            is_enabled=False,
        )

    row = crud.get_user_channel_config(session=session, user_id=user_id, channel=channel)
    is_enabled = row.is_enabled if row is not None else True
    config = dict(row.config) if row is not None else {}

    errors: list[str] = []
    if not is_enabled:
        errors.append(f"channel_{channel.value}_disabled")

    if channel == ChannelType.email and not settings.emails_enabled:
        if not config.get("allow_simulated", True):
            errors.append("email_delivery_disabled")

    return ConfigValidation(
        valid=len(errors) == 0,
        errors=errors,
        channel=channel,
        is_enabled=is_enabled,
        config=config,
    )
