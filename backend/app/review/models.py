from datetime import datetime

from pydantic import BaseModel


class ResolveRequest(BaseModel):
    decision: str  # "approve" | "self_resolved" | "reject"
    edited_message: str | None = None
    resolution_note: str | None = None
    reassign_to: str | None = None  # intent to re-route to on reject
    resolved_by: str | None = None


class ResolveResult(BaseModel):
    success: bool
    new_status: str | None


class ReviewQueueItem(BaseModel):
    id: int
    customer_email: str
    customer_name: str | None
    original_message: str
    ai_intent: str
    ai_sentiment: str
    confidence: float
    priority: str
    feature_tag: str | None
    ai_draft_response: str | None
    action_type: str | None
    created_at: datetime | None


class ReviewCustomer(BaseModel):
    id: int | None
    email: str
    name: str | None
    tier: str | None


class ActionHistoryItem(BaseModel):
    id: int
    action_type: str | None
    outgoing_message: str | None
    status: str | None
    created_at: datetime | None


class AttachmentItem(BaseModel):
    id: int
    filename: str | None
    file_type: str | None
    size: int | None
    s3_url: str | None


class ReviewDetail(BaseModel):
    id: int
    customer: ReviewCustomer
    channel: str | None
    original_message: str
    ai_intent: str | None
    ai_sentiment: str | None
    confidence: float | None
    priority: str | None
    feature_tag: str | None
    is_spam: bool | None
    status: str | None
    resolved_by: str | None
    resolution_note: str | None
    created_at: datetime | None
    action_history: list[ActionHistoryItem]
    attachments: list[AttachmentItem]
