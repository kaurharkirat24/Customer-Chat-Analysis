"""Validation for the LLM extraction output.

The model's JSON is untrusted. Types are validated strictly so genuinely malformed
output (bad JSON, non-numeric confidence) raises and is retried upstream. Enum-label
mismatches are coerced to a safe default with a warning rather than failing the whole
interaction, since these fields are stored metadata; routing is driven by `route` (checked
against the graph's ROUTE_TO_NODE) and the confidence floor."""
from loguru import logger
from pydantic import BaseModel, field_validator

VALID_SENTIMENTS = frozenset({"Positive", "Neutral", "Negative", "Highly Frustrated"})
VALID_PRIORITIES = frozenset({"P0", "P1", "P2", "P3"})

DEFAULT_SENTIMENT = "Neutral"
DEFAULT_PRIORITY = "P3"


class ExtractionResult(BaseModel):
    intent: str = "General Support"
    sentiment: str = DEFAULT_SENTIMENT
    confidence: float = 1.0
    priority: str = DEFAULT_PRIORITY
    feature: str | None = None
    is_spam: bool = False
    route: str = "default"

    @field_validator("confidence")
    @classmethod
    def _clamp_confidence(cls, v: float) -> float:
        return min(1.0, max(0.0, v))

    @field_validator("sentiment")
    @classmethod
    def _known_sentiment(cls, v: str) -> str:
        if v not in VALID_SENTIMENTS:
            logger.warning(f"LLM returned unknown sentiment '{v}', defaulting to {DEFAULT_SENTIMENT}")
            return DEFAULT_SENTIMENT
        return v

    @field_validator("priority")
    @classmethod
    def _known_priority(cls, v: str) -> str:
        if v not in VALID_PRIORITIES:
            logger.warning(f"LLM returned unknown priority '{v}', defaulting to {DEFAULT_PRIORITY}")
            return DEFAULT_PRIORITY
        return v
