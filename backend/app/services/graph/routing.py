from app.models.notification import ChannelType, Notification
from app.models.user import User


def resolve_recipient(*, notification: Notification, user: User) -> str:
    if notification.channel == ChannelType.email:
        return user.email
    return notification.recipient or ""
