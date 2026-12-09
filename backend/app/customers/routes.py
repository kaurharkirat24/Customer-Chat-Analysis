from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.customers.models import CustomerDetail, CustomerInteraction, CustomerPage, CustomerSummary
from app.db.database import get_db
from app.db.schemas import Customer, Interaction

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("/", response_model=CustomerPage)
def get_all_customers(page: int = 1, page_size: int = 20, search: str = "", db: Session = Depends(get_db)):
    """Paginated customers with interaction count and last interaction (page_size max 100)."""
    if page < 1:
        page = 1
    if page_size < 1 or page_size > 100:
        page_size = 20

    query = db.query(Customer)
    if search:
        query = query.filter(
            Customer.email.icontains(search, autoescape=True) | Customer.name.icontains(search, autoescape=True)
        )

    total = query.count()
    customers = (
        query
        .order_by(Customer.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    ids = [c.id for c in customers]

    counts = dict(
        db.query(Interaction.customer_id, func.count(Interaction.id))
        .filter(Interaction.customer_id.in_(ids))
        .group_by(Interaction.customer_id)
        .all()
    )
    latest_ids = (
        db.query(func.max(Interaction.id))
        .filter(Interaction.customer_id.in_(ids))
        .group_by(Interaction.customer_id)
    )
    latest = {it.customer_id: it for it in db.query(Interaction).filter(Interaction.id.in_(latest_ids))}

    return CustomerPage(
        total=total,
        page=page,
        page_size=page_size,
        customers=[
            CustomerSummary(
                id=c.id,
                email=c.email,
                name=c.name or "Unknown",
                tier=c.tier or "Standard",
                interaction_count=counts.get(c.id, 0),
                last_interaction_date=latest[c.id].created_at if c.id in latest else None,
                last_intent=latest[c.id].ai_intent if c.id in latest else None,
                last_status=latest[c.id].status if c.id in latest else None,
            )
            for c in customers
        ],
    )


@router.get("/{customer_id}", response_model=CustomerDetail)
def get_customer_detail(customer_id: int, db: Session = Depends(get_db)):
    """A single customer with all their interactions, newest first."""
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    interactions = (
        db.query(Interaction)
        .filter(Interaction.customer_id == customer.id)
        .order_by(Interaction.id.desc())
        .all()
    )

    return CustomerDetail(
        id=customer.id,
        email=customer.email,
        name=customer.name or "Unknown",
        tier=customer.tier or "Standard",
        created_at=customer.created_at,
        interactions=[
            CustomerInteraction(
                id=it.id,
                channel=it.channel,
                original_message=it.original_message,
                ai_intent=it.ai_intent,
                ai_sentiment=it.ai_sentiment,
                confidence=it.confidence_score,
                priority=it.priority,
                feature_tag=it.feature_tag,
                status=it.status,
                created_at=it.created_at,
            )
            for it in interactions
        ],
    )
