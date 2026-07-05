import re
from datetime import datetime, timezone
from typing import Any

from app.models.notification import ChannelType, DeliveryStatus
from app.services.agents.base import AgentContext, AgentRunResult, BaseChannelAgent

_SMS_MAX_LENGTH = 160
_PHONE_RE = re.compile(r"^\+?[0-9]{7,15}$")


def _validate_phone(recipient: str) -> str | None:
    normalized = recipient.replace(" ", "").replace("-", "")
    if not _PHONE_RE.match(normalized):
        return "Invalid phone number format"
    return None


class SMSAgent(BaseChannelAgent):
    channel = ChannelType.sms
    validation_step_name = "validate_phone"

    async def validate(self, ctx: AgentContext) -> str | None:
        return _validate_phone(ctx.recipient)

    async def send(self, ctx: AgentContext) -> AgentRunResult:
        steps: list[str] = []
        if ctx.rag_step:
            steps.append(ctx.rag_step)

        steps.append("validate_phone")
        profile = await ctx.mcp.get_user_profile(ctx.user_id)
        steps.append("load_user_profile")

        content = (
            ctx.enriched_content.content if ctx.enriched_content else ctx.notification.content
        )
        content_length = len(content)

        if content_length > _SMS_MAX_LENGTH:
            steps.append("validate_content_length")
            return AgentRunResult(
                status=DeliveryStatus.failed,
                details={
                    "phone_number": ctx.recipient,
                    "content_length": content_length,
                    "max_length": _SMS_MAX_LENGTH,
                    "recipient_name": profile.full_name,
                },
                error=f"SMS content exceeds {_SMS_MAX_LENGTH} characters",
                steps=steps,
            )

        steps.append("validate_content_length")
        sent_at = datetime.now(timezone.utc).isoformat()
        steps.append("register_send")

        return AgentRunResult(
            status=DeliveryStatus.success,
            details={
                "phone_number": ctx.recipient,
                "content_length": content_length,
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
            return {"steps": steps, "phone_number": ctx.recipient}

        details = {"steps": steps, **send_result.details}
        if send_result.error:
            details["error"] = send_result.error
        return details
