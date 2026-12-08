from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload, selectinload

from app.db.database import get_db
from app.db.schemas import Customer, Interaction
from app.interactions.handler import process_incoming
from app.interactions.models import AIAnalysis, DashboardStats, InteractionListItem, MockEmailPayload, MockIngestResult
from app.interactions.utils import message_preview, timeframe_start

router = APIRouter(prefix="/interactions", tags=["interactions"])


@router.post("/mock", response_model=MockIngestResult)
def ingest_mock_email(payload: MockEmailPayload, db: Session = Depends(get_db)):
    interaction, action_log = process_incoming(
        db,
        email=payload.email,
        name=payload.name,
        text=payload.message,
        channel="Email (Mock)",
        send_replies=False,
    )
    failed = interaction.status == "Failed_AI_Analysis"
    return MockIngestResult(
        message="AI analysis failed" if failed else "Processed successfully",
        interaction_id=interaction.id,
        ai_analysis=AIAnalysis(intent=interaction.ai_intent, sentiment=interaction.ai_sentiment),
        action_taken=action_log.action_type,
    )


@router.get("/stats", response_model=DashboardStats)
def get_dashboard_stats(timeframe: str = "all", db: Session = Depends(get_db)):
    """Dashboard numbers over all non-spam interactions; the review queue ignores the timeframe."""
    not_spam = db.query(Interaction).filter(Interaction.is_spam.isnot(True))
    in_timeframe = not_spam
    since = timeframe_start(timeframe)
    if since:
        in_timeframe = in_timeframe.filter(Interaction.created_at >= since)

    total = in_timeframe.count()
    churn_risk = in_timeframe.filter(or_(
        Interaction.ai_intent.ilike("%cancel%"),
        Interaction.ai_intent.ilike("%downgrade%"),
        Interaction.ai_sentiment.ilike("%negative%"),
        Interaction.ai_sentiment.ilike("%frustrat%"),
    )).count()
    auto_resolved = in_timeframe.filter(Interaction.status.in_(["Action_Taken", "Logged"])).count()

    return DashboardStats(
        total=total,
        churn_risk=churn_risk,
        auto_resolved_percent=round(100 * auto_resolved / total) if total else 0,
        review_queue=not_spam.filter(Interaction.status == "Draft_Pending_Approval").count(),
    )


@router.get("/", response_model=list[InteractionListItem])
def get_recent_interactions(
    timeframe: str = Query("all", description="Timeframe filter: 1h, 1d, 15d, 30d, 1y, all"),
    search: str = Query("", description="Search by email or message content"),
    status: str = Query("", description="Filter by status"),
    intent: str = Query("", description="Filter by intent"),
    priority: str = Query("", description="Filter by priority"),
    db: Session = Depends(get_db)
):
    """The 100 most recent interactions matching the filters."""
    query = db.query(Interaction).options(
        joinedload(Interaction.customer),
        selectinload(Interaction.action_logs),
        selectinload(Interaction.attachments),
    )

    since = timeframe_start(timeframe)
    if since:
        query = query.filter(Interaction.created_at >= since)
    if status:
        query = query.filter(Interaction.status == status)
    if intent:
        query = query.filter(Interaction.ai_intent.ilike(f"%{intent}%"))
    if priority:
        query = query.filter(Interaction.priority == priority)
    if search:
        query = query.join(Customer, Interaction.customer_id == Customer.id).filter(
            (Customer.email.ilike(f"%{search}%")) |
            (Interaction.original_message.ilike(f"%{search}%"))
        )

    interactions = query.order_by(Interaction.id.desc()).limit(100).all()

    results = []
    for it in interactions:
        customer = it.customer
        first_log = min(it.action_logs, key=lambda log: log.id, default=None)
        results.append(InteractionListItem(
            id=it.id,
            user=customer.email if customer else "Unknown",
            customer_name=customer.name if customer else "Unknown",
            intent=it.ai_intent or "Unknown",
            sentiment=it.ai_sentiment or "Pending",
            action=first_log.action_type if first_log else "Pending",
            priority=it.priority or "P3",
            confidence=it.confidence_score or 1.0,
            status=it.status or "Pending",
            feature=it.feature_tag,
            is_spam=it.is_spam,
            message_preview=message_preview(it.original_message),
            has_attachments=bool(it.attachments),
            attachment_names=[a.filename for a in it.attachments],
            created_at=it.created_at,
        ))
    return results
