from app.models.notification import ChannelType
from app.services.channels.base import ChannelSender
from app.services.channels.email import EmailSender
from app.services.channels.push import PushSender
from app.services.channels.sms import SmsSender

CHANNEL_SENDERS: dict[ChannelType, ChannelSender] = {
    ChannelType.email: EmailSender(),
    ChannelType.sms: SmsSender(),
    ChannelType.push: PushSender(),
}


def get_channel_sender(channel: ChannelType) -> ChannelSender:
    sender = CHANNEL_SENDERS.get(channel)
    if sender is None:
        raise ValueError(f"No sender registered for channel: {channel}")
    return sender
