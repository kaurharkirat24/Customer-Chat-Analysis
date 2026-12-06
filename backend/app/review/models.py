from typing import Optional

from pydantic import BaseModel


class ResolveRequest(BaseModel):
    decision: str  # "approve" | "self_resolved" | "reject"
    edited_message: Optional[str] = None
    resolution_note: Optional[str] = None
    reassign_to: Optional[str] = None  # intent to re-route to on reject
    resolved_by: Optional[str] = None
