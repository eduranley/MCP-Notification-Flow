from datetime import datetime, timezone
from typing import Any

from app.models.notification import ChannelType, DeliveryStatus
from app.services.agents.base import AgentContext, AgentRunResult, BaseChannelAgent

_MIN_DEVICE_TOKEN_LENGTH = 16


class PushAgent(BaseChannelAgent):
    channel = ChannelType.push
    validation_step_name = "validate_device_token"

    async def validate(self, ctx: AgentContext) -> str | None:
        if len(ctx.recipient) < _MIN_DEVICE_TOKEN_LENGTH:
            return "Invalid device token"
        return None

    async def send(self, ctx: AgentContext) -> AgentRunResult:
        steps: list[str] = []
        if ctx.rag_step:
            steps.append(ctx.rag_step)

        steps.append("validate_device_token")
        profile = await ctx.mcp.get_user_profile(ctx.user_id)
        steps.append("load_user_profile")

        payload = {
            "title": (
                ctx.enriched_content.title
                if ctx.enriched_content
                else ctx.notification.title
            ),
            "body": (
                ctx.enriched_content.content
                if ctx.enriched_content
                else ctx.notification.content
            ),
        }
        steps.append("format_payload")

        sent_at = datetime.now(timezone.utc).isoformat()
        delivery_state = "delivered_simulated"
        steps.append("register_send")

        return AgentRunResult(
            status=DeliveryStatus.success,
            details={
                "device_token": ctx.recipient[:8] + "...",
                "payload": payload,
                "delivery_state": delivery_state,
                "registered_at": sent_at,
                "recipient_name": profile.full_name,
                **(
                    {"rag_source": "notification_embeddings"}
                    if ctx.enriched_content and ctx.enriched_content.source == "rag"
                    else {}
                ),
            },
            steps=steps,
        )

    async def log(
        self,
        ctx: AgentContext,
        send_result: AgentRunResult | None,
        steps: list[str],
    ) -> dict[str, Any]:
        if send_result is None:
            details: dict[str, Any] = {"steps": steps}
            if self.validation_step_name in steps:
                details["device_token_length"] = len(ctx.recipient)
                details["min_length"] = _MIN_DEVICE_TOKEN_LENGTH
            return details

        return {"steps": steps, **send_result.details}
