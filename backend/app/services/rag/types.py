from dataclasses import dataclass


@dataclass(frozen=True)
class EnrichedContent:
    title: str
    content: str
    source: str = "passthrough"


@dataclass(frozen=True)
class TemplateExample:
    title: str
    content: str
    score: float | None = None
