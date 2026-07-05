import json
import re
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.notification import ChannelType, Notification
from app.services.mcp.schemas import NotificationMCPClient
from app.services.rag.config import indexing_enabled
from app.services.rag.generic import is_generic
from app.services.rag.prompts import (
    build_enrichment_system_prompt,
    channel_constraints,
    format_examples_block,
)
from app.services.rag.retriever import retrieve_similar_templates
from app.services.rag.types import EnrichedContent, TemplateExample

_SMS_MAX_LENGTH = 160
_PUSH_TITLE_MAX = 50
_PUSH_BODY_MAX = 200
_EMAIL_TITLE_MAX = 255


class GeneratedNotificationContent(BaseModel):
    title: str
    content: str


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match is None:
            raise
        return json.loads(match.group(0))


def apply_channel_constraints(
    *, channel: ChannelType, title: str, content: str
) -> GeneratedNotificationContent:
    title = title.strip()
    content = content.strip()

    if channel == ChannelType.sms and len(content) > _SMS_MAX_LENGTH:
        content = content[:_SMS_MAX_LENGTH]
    if channel == ChannelType.push:
        title = title[:_PUSH_TITLE_MAX]
        content = content[:_PUSH_BODY_MAX]
    if channel == ChannelType.email:
        title = title[:_EMAIL_TITLE_MAX]

    return GeneratedNotificationContent(title=title, content=content)


async def generate_enriched_content(
    *,
    channel: ChannelType,
    title: str,
    content: str,
    recipient_name: str | None,
    examples: list[TemplateExample],
    llm: BaseChatModel | None = None,
) -> GeneratedNotificationContent:
    if llm is None:
        from langchain_openai import ChatOpenAI

        if not settings.OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY required for RAG enrichment")
        llm = ChatOpenAI(
            model=settings.RAG_LLM_MODEL,
            api_key=settings.OPENAI_API_KEY,
            temperature=0.2,
        )

    system_prompt = build_enrichment_system_prompt(channel)
    human_prompt = (
        f"Recipient name: {recipient_name or 'unknown'}\n"
        f"Generic title: {title}\n"
        f"Generic content: {content}\n\n"
        f"Similar past notifications:\n{format_examples_block(examples)}\n\n"
        f"Channel constraints reminder: {channel_constraints(channel)}"
    )

    response = await llm.ainvoke(
        [
            SystemMessage(content=system_prompt),
            HumanMessage(content=human_prompt),
        ]
    )
    raw = response.content if isinstance(response.content, str) else str(response.content)
    payload = GeneratedNotificationContent.model_validate(_extract_json(raw))
    return apply_channel_constraints(
        channel=channel, title=payload.title, content=payload.content
    )


async def enrich_notification_content(
    session: Session,
    notification: Notification,
    *,
    mcp_client: NotificationMCPClient,
    llm: BaseChatModel | None = None,
    embedder: Any | None = None,
) -> tuple[EnrichedContent | None, str]:
    """Return enriched content (if any) and the RAG step name for delivery details."""
    if not is_generic(notification.title, notification.content):
        return None, "passthrough_content"

    if not indexing_enabled() and llm is None:
        return None, "passthrough_content"

    profile = await mcp_client.get_user_profile(notification.user_id)
    query_text = f"{notification.title}\n{notification.content}"
    examples = await retrieve_similar_templates(
        session,
        channel=notification.channel,
        query_text=query_text,
        embedder=embedder,
    )

    try:
        generated = await generate_enriched_content(
            channel=notification.channel,
            title=notification.title,
            content=notification.content,
            recipient_name=profile.full_name,
            examples=examples,
            llm=llm,
        )
    except Exception:
        return None, "passthrough_content"

    return (
        EnrichedContent(
            title=generated.title,
            content=generated.content,
            source="rag",
        ),
        "rag_enrich",
    )
