from datetime import datetime

from pydantic import BaseModel, EmailStr


class MockEmailPayload(BaseModel):
    email: EmailStr
    name: str
    message: str


class AIAnalysis(BaseModel):
    intent: str | None
    sentiment: str | None


class MockIngestResult(BaseModel):
    message: str
    interaction_id: int
    ai_analysis: AIAnalysis
    action_taken: str | None


class InteractionListItem(BaseModel):
    id: int
    user: str
    customer_name: str | None
    intent: str
    sentiment: str
    action: str | None
    priority: str
    confidence: float
    status: str
    feature: str | None
    is_spam: bool | None
    message_preview: str
    has_attachments: bool
    attachment_names: list[str | None]
    created_at: datetime | None


class DashboardStats(BaseModel):
    total: int
    churn_risk: int
    auto_resolved_percent: int
    review_queue: int
