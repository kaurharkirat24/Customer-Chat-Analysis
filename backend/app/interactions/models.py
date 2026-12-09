from datetime import datetime

from pydantic import BaseModel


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
