from app.models.notification import ChannelType
from app.services.agents.base import BaseChannelAgent
from app.services.agents.email_agent import EmailAgent
from app.services.agents.push_agent import PushAgent
from app.services.agents.sms_agent import SMSAgent

CHANNEL_AGENTS: dict[ChannelType, BaseChannelAgent] = {
    ChannelType.email: EmailAgent(),
    ChannelType.sms: SMSAgent(),
    ChannelType.push: PushAgent(),
}


def get_agent(channel: ChannelType) -> BaseChannelAgent:
    agent = CHANNEL_AGENTS.get(channel)
    if agent is None:
        raise ValueError(f"No agent registered for channel: {channel}")
    return agent
