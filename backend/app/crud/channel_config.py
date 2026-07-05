import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.channel_config import UserChannelConfig
from app.models.notification import ChannelType


def get_user_channel_config(
    *, session: Session, user_id: uuid.UUID, channel: ChannelType
) -> UserChannelConfig | None:
    return session.scalars(
        select(UserChannelConfig).where(
            UserChannelConfig.user_id == user_id,
            UserChannelConfig.channel == channel,
        )
    ).first()


def upsert_user_channel_config(
    *,
    session: Session,
    user_id: uuid.UUID,
    channel: ChannelType,
    is_enabled: bool = True,
    config: dict[str, Any] | None = None,
) -> UserChannelConfig:
    row = get_user_channel_config(session=session, user_id=user_id, channel=channel)
    if row is None:
        row = UserChannelConfig(
            user_id=user_id,
            channel=channel,
            is_enabled=is_enabled,
            config=config or {},
        )
        session.add(row)
    else:
        row.is_enabled = is_enabled
        if config is not None:
            row.config = config
        session.add(row)
    session.commit()
    session.refresh(row)
    return row
