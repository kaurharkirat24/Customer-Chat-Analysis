from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.attachments.storage import generate_presigned_url
from app.db.database import get_db
from app.db.schemas import ActionLog, Attachment, Customer, Interaction
from app.review.handler import DECISIONS, EmailSendError, resolve
from app.review.models import ResolveRequest

router = APIRouter(prefix="/review", tags=["review"])


@router.get("/queue")
def get_review_queue(db: Session = Depends(get_db)):
    """Return all interactions needing human review, sorted by priority."""
    interactions = (
        db.query(Interaction)
        .filter(Interaction.status == "Draft_Pending_Approval")
        .order_by(
            # "P0" < "P1" < ..., so ascending order puts the highest priority first
            Interaction.priority.asc(),
            Interaction.id.desc()
        )
        .all()
    )

    results = []
    for it in interactions:
        customer = db.query(Customer).filter(Customer.id == it.customer_id).first()
        log = db.query(ActionLog).filter(ActionLog.interaction_id == it.id).first()
        results.append({
            "id": it.id,
            "customer_email": customer.email if customer else "Unknown",
            "customer_name": customer.name if customer else "Unknown",
            "original_message": it.original_message,
            "ai_intent": it.ai_intent or "Unknown",
            "ai_sentiment": it.ai_sentiment or "Unknown",
            "confidence": it.confidence_score or 0,
            "priority": it.priority or "P3",
            "feature_tag": it.feature_tag,
            "ai_draft_response": log.outgoing_message if log else None,
            "action_type": log.action_type if log else None,
            "created_at": it.created_at.isoformat() if it.created_at else None,
        })
    return results


@router.get("/{interaction_id}")
def get_review_detail(interaction_id: int, db: Session = Depends(get_db)):
    """Return full detail of a single interaction for review."""
    interaction = db.query(Interaction).filter(Interaction.id == interaction_id).first()
    if not interaction:
        raise HTTPException(status_code=404, detail="Interaction not found")

    customer = db.query(Customer).filter(Customer.id == interaction.customer_id).first()
    logs = (
        db.query(ActionLog)
        .filter(ActionLog.interaction_id == interaction.id)
        .order_by(ActionLog.id.asc())
        .all()
    )

    attachments = (
        db.query(Attachment)
        .filter(Attachment.interaction_id == interaction.id)
        .all()
    )

    return {
        "id": interaction.id,
        "customer": {
            "id": customer.id if customer else None,
            "email": customer.email if customer else "Unknown",
            "name": customer.name if customer else "Unknown",
            "tier": customer.tier if customer else "Standard",
        },
        "channel": interaction.channel,
        "original_message": interaction.original_message,
        "ai_intent": interaction.ai_intent,
        "ai_sentiment": interaction.ai_sentiment,
        "confidence": interaction.confidence_score,
        "priority": interaction.priority,
        "feature_tag": interaction.feature_tag,
        "is_spam": interaction.is_spam,
        "status": interaction.status,
        "resolved_by": interaction.resolved_by,
        "resolution_note": interaction.resolution_note,
        "created_at": interaction.created_at.isoformat() if interaction.created_at else None,
        "action_history": [
            {
                "id": log.id,
                "action_type": log.action_type,
                "outgoing_message": log.outgoing_message,
                "status": log.status,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log in logs
        ],
        "attachments": [
            {
                "id": att.id,
                "filename": att.filename,
                "file_type": att.file_type,
                "size": att.size,
                "s3_url": generate_presigned_url(att.s3_key) if hasattr(att, 's3_key') and att.s3_key else att.s3_url
            }
            for att in attachments
        ]
    }


@router.post("/{interaction_id}/resolve")
def resolve_interaction(interaction_id: int, req: ResolveRequest, db: Session = Depends(get_db)):
    """Human resolves a pending review item."""
    interaction = db.query(Interaction).filter(Interaction.id == interaction_id).first()
    if not interaction:
        raise HTTPException(status_code=404, detail="Interaction not found")

    if req.decision not in DECISIONS:
        raise HTTPException(status_code=400, detail="Invalid decision. Must be: approve, self_resolved, or reject.")

    try:
        resolve(db, interaction, req)
    except EmailSendError as e:
        raise HTTPException(status_code=500, detail=f"Failed to send email: {e}")

    return {"success": True, "new_status": interaction.status}
