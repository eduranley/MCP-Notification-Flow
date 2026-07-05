import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, ClassVar

from app.models.notification import ChannelType, DeliveryStatus, Notification
from app.services.mcp.schemas import NotificationMCPClient


from app.services.rag.types import EnrichedContent


@dataclass(frozen=True)
class AgentContext:
    notification: Notification
    recipient: str
    user_id: uuid.UUID
    mcp: NotificationMCPClient
    enriched_content: EnrichedContent | None = None
    rag_step: str | None = None


@dataclass(frozen=True)
class AgentRunResult:
    status: DeliveryStatus
    details: dict[str, Any]
    error: str | None = None
    steps: list[str] = field(default_factory=list)


class BaseChannelAgent(ABC):
    channel: ClassVar[ChannelType]
    validation_step_name: ClassVar[str]

    async def run(self, ctx: AgentContext) -> AgentRunResult:
        config = await ctx.mcp.validate_channel_config(ctx.user_id, self.channel)
        if not config.valid:
            error = ", ".join(config.errors)
            details = await self.log(ctx, None, ["validate_channel_config"])
            return AgentRunResult(
                status=DeliveryStatus.failed,
                details=details,
                error=error,
                steps=details.get("steps", ["validate_channel_config"]),
            )

        validation_error = await self.validate(ctx)
        if validation_error:
            steps = [self.validation_step_name]
            details = await self.log(ctx, None, steps)
            return AgentRunResult(
                status=DeliveryStatus.failed,
                details=details,
                error=validation_error,
                steps=details.get("steps", steps),
            )

        send_result = await self.send(ctx)
        steps = list(send_result.steps)
        if send_result.status == DeliveryStatus.failed:
            details = await self.log(ctx, send_result, steps)
            return AgentRunResult(
                status=DeliveryStatus.failed,
                details=details,
                error=send_result.error,
                steps=details.get("steps", steps),
            )

        details = await self.log(ctx, send_result, steps)
        return AgentRunResult(
            status=DeliveryStatus.success,
            details=details,
            steps=details.get("steps", steps),
        )

    @abstractmethod
    async def validate(self, ctx: AgentContext) -> str | None: ...

    @abstractmethod
    async def send(self, ctx: AgentContext) -> AgentRunResult: ...

    @abstractmethod
    async def log(
        self,
        ctx: AgentContext,
        send_result: AgentRunResult | None,
        steps: list[str],
    ) -> dict[str, Any]: ...
