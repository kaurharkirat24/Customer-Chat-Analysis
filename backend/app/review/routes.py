from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload, selectinload

from app.attachments.storage import generate_presigned_url
from app.auth.dependencies import get_current_user
from app.db.database import get_db
from app.db.schemas import Interaction, InternalUser
from app.review.handler import DECISIONS, EmailSendError, NoCustomerEmail, resolve
from app.review.models import (
    ActionHistoryItem,
    AttachmentItem,
    ResolveRequest,
    ResolveResult,
    ReviewCustomer,
    ReviewDetail,
    ReviewQueueItem,
)

router = APIRouter(prefix="/review", tags=["review"])


@router.get("/queue", response_model=list[ReviewQueueItem])
def get_review_queue(db: Session = Depends(get_db)):
    """All interactions needing human review, highest priority first."""
    interactions = (
        db.query(Interaction)
        .options(joinedload(Interaction.customer), selectinload(Interaction.action_logs))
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
        customer = it.customer
        first_log = min(it.action_logs, key=lambda log: log.id, default=None)
        results.append(ReviewQueueItem(
            id=it.id,
            customer_email=customer.email if customer else "Unknown",
            customer_name=customer.name if customer else "Unknown",
            original_message=it.original_message,
            ai_intent=it.ai_intent or "Unknown",
            ai_sentiment=it.ai_sentiment or "Unknown",
            confidence=it.confidence_score or 0,
            priority=it.priority or "P3",
            feature_tag=it.feature_tag,
            ai_draft_response=first_log.outgoing_message if first_log else None,
            action_type=first_log.action_type if first_log else None,
            created_at=it.created_at,
        ))
    return results


@router.get("/{interaction_id}", response_model=ReviewDetail)
def get_review_detail(interaction_id: int, db: Session = Depends(get_db)):
    """Full detail of a single interaction for review."""
    interaction = (
        db.query(Interaction)
        .options(
            joinedload(Interaction.customer),
            selectinload(Interaction.action_logs),
            selectinload(Interaction.attachments),
        )
        .filter(Interaction.id == interaction_id)
        .first()
    )
    if not interaction:
        raise HTTPException(status_code=404, detail="Interaction not found")

    customer = interaction.customer
    return ReviewDetail(
        id=interaction.id,
        customer=ReviewCustomer(
            id=customer.id if customer else None,
            email=customer.email if customer else "Unknown",
            name=customer.name if customer else "Unknown",
            tier=customer.tier if customer else "Standard",
        ),
        channel=interaction.channel,
        original_message=interaction.original_message,
        ai_intent=interaction.ai_intent,
        ai_sentiment=interaction.ai_sentiment,
        confidence=interaction.confidence_score,
        priority=interaction.priority,
        feature_tag=interaction.feature_tag,
        is_spam=interaction.is_spam,
        status=interaction.status,
        resolved_by=interaction.resolved_by,
        resolution_note=interaction.resolution_note,
        created_at=interaction.created_at,
        action_history=[
            ActionHistoryItem(
                id=log.id,
                action_type=log.action_type,
                outgoing_message=log.outgoing_message,
                status=log.status,
                created_at=log.created_at,
            )
            for log in sorted(interaction.action_logs, key=lambda log: log.id)
        ],
        attachments=[
            AttachmentItem(
                id=att.id,
                filename=att.filename,
                file_type=att.file_type,
                size=att.size,
                s3_url=generate_presigned_url(att.s3_key) if att.s3_key else att.s3_url,
            )
            for att in interaction.attachments
        ],
    )


@router.post("/{interaction_id}/resolve", response_model=ResolveResult)
def resolve_interaction(
    interaction_id: int,
    req: ResolveRequest,
    db: Session = Depends(get_db),
    user: InternalUser = Depends(get_current_user),
):
    """Human resolves a pending review item."""
    interaction = db.query(Interaction).filter(Interaction.id == interaction_id).first()
    if not interaction:
        raise HTTPException(status_code=404, detail="Interaction not found")

    if req.decision not in DECISIONS:
        raise HTTPException(status_code=400, detail="Invalid decision. Must be: approve, self_resolved, or reject.")

    try:
        resolve(db, interaction, req, resolved_by=user.email)
    except NoCustomerEmail as e:
        raise HTTPException(status_code=400, detail=str(e))
    except EmailSendError as e:
        raise HTTPException(status_code=500, detail=f"Failed to send email: {e}")

    return ResolveResult(success=True, new_status=interaction.status)
