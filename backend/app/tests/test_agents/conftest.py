import uuid

import pytest

from app.models.notification import ChannelType, Notification, NotificationStatus
from app.services.agents.base import AgentContext
from tests.test_agents.fake_mcp import FakeMCPClient


@pytest.fixture()
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture()
def fake_mcp(user_id):
    return FakeMCPClient(user_id=user_id)


def make_notification(
    *,
    user_id: uuid.UUID,
    channel: ChannelType,
    title: str = "Test",
    content: str = "Content",
    recipient: str | None = None,
) -> Notification:
    return Notification(
        id=uuid.uuid4(),
        user_id=user_id,
        title=title,
        content=content,
        channel=channel,
        recipient=recipient,
        status=NotificationStatus.pending,
    )


@pytest.fixture()
def make_agent_context(user_id, fake_mcp):
    def _make(
        *,
        channel: ChannelType,
        recipient: str,
        title: str = "Test",
        content: str = "Content",
        mcp: FakeMCPClient | None = None,
    ) -> AgentContext:
        notification = make_notification(
            user_id=user_id,
            channel=channel,
            title=title,
            content=content,
            recipient=recipient,
        )
        return AgentContext(
            notification=notification,
            recipient=recipient,
            user_id=user_id,
            mcp=mcp or fake_mcp,
        )

    return _make
