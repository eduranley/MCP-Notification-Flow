from app.models.notification import ChannelType


def channel_constraints(channel: ChannelType) -> str:
    match channel:
        case ChannelType.email:
            return (
                "Email HTML body. Subject/title max 255 characters. "
                "Use simple HTML tags (<p>, <h1>, <strong>)."
            )
        case ChannelType.sms:
            return "Plain text SMS. Content MUST be 160 characters or fewer. No HTML."
        case ChannelType.push:
            return (
                "Push notification. Title max 50 characters, body max 200 characters. "
                "Plain text only."
            )
    return "Keep content concise and channel-appropriate."


def build_enrichment_system_prompt(channel: ChannelType) -> str:
    constraints = channel_constraints(channel)
    return (
        "You personalize notification templates for a delivery system. "
        "Given generic input and similar past notifications, produce a specific "
        f"title and content for the {channel.value} channel. "
        f"Constraints: {constraints} "
        "Respond with JSON only: {\"title\": \"...\", \"content\": \"...\"}"
    )


def format_examples_block(examples: list) -> str:
    if not examples:
        return "No similar past notifications found."
    blocks = []
    for index, example in enumerate(examples, start=1):
        score = (
            f" (similarity={example.score:.3f})"
            if example.score is not None
            else ""
        )
        blocks.append(
            f"Example {index}{score}:\n"
            f"Title: {example.title}\n"
            f"Content: {example.content}"
        )
    return "\n\n".join(blocks)
