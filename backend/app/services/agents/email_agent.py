import re
from datetime import datetime, timezone
from typing import Any

from app.models.notification import ChannelType, DeliveryStatus
from app.services.agents.base import AgentContext, AgentRunResult, BaseChannelAgent

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_email(recipient: str) -> str | None:
    if not _EMAIL_RE.match(recipient):
        return "Invalid email recipient format"
    return None


def _build_email_template(
    *, title: str, content: str, recipient: str, recipient_name: str | None = None
) -> str:
    salutation = f"<p>Hi {recipient_name},</p>" if recipient_name else ""
    return (
        f"<html><body>"
        f"{salutation}"
        f"<h1>{title}</h1>"
        f"<p>{content}</p>"
        f"<hr><small>To: {recipient}</small>"
        f"</body></html>"
    )


class EmailAgent(BaseChannelAgent):
    channel = ChannelType.email
    validation_step_name = "validate_recipient"

    async def validate(self, ctx: AgentContext) -> str | None:
        return _validate_email(ctx.recipient)

    async def send(self, ctx: AgentContext) -> AgentRunResult:
        steps: list[str] = []
        if ctx.rag_step:
            steps.append(ctx.rag_step)

        steps.append("validate_recipient")

        profile = await ctx.mcp.get_user_profile(ctx.user_id)
        steps.append("load_user_profile")

        title = ctx.enriched_content.title if ctx.enriched_content else ctx.notification.title
        content = (
            ctx.enriched_content.content if ctx.enriched_content else ctx.notification.content
        )

        template = _build_email_template(
            title=title,
            content=content,
            recipient=ctx.recipient,
            recipient_name=profile.full_name,
        )
        steps.append("generate_template")

        sent_at = datetime.now(timezone.utc).isoformat()
        steps.append("register_send")

        return AgentRunResult(
            status=DeliveryStatus.success,
            details={
                "template_preview": template[:200],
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
            return {"steps": steps, "recipient": ctx.recipient}

        details = {
            "steps": steps,
            "recipient": ctx.recipient,
            **send_result.details,
        }
        return details
