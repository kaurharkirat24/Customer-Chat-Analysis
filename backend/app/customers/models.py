from datetime import datetime

from pydantic import BaseModel


class CustomerSummary(BaseModel):
    id: int
    email: str
    name: str
    tier: str
    interaction_count: int
    last_interaction_date: datetime | None
    last_intent: str | None
    last_status: str | None


class CustomerPage(BaseModel):
    total: int
    page: int
    page_size: int
    customers: list[CustomerSummary]


class CustomerInteraction(BaseModel):
    id: int
    channel: str | None
    original_message: str
    ai_intent: str | None
    ai_sentiment: str | None
    confidence: float | None
    priority: str | None
    feature_tag: str | None
    status: str | None
    created_at: datetime | None


class CustomerDetail(BaseModel):
    id: int
    email: str
    name: str
    tier: str
    created_at: datetime | None
    interactions: list[CustomerInteraction]
