import enum
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.database import Base


class InternalUser(Base):
    __tablename__ = "internal_users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    name = Column(String)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    name = Column(String)
    tier = Column(String, default="Standard")  # Standard | Enterprise | VIP
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    interactions = relationship("Interaction", back_populates="customer")


class Interaction(Base):
    __tablename__ = "interactions"
    __table_args__ = (
        Index('ix_interactions_customer_id', 'customer_id'),
        Index('ix_interactions_status', 'status'),
        Index('ix_interactions_created_at', 'created_at'),
    )

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"))
    channel = Column(String)
    is_spam = Column(Boolean, default=False, index=True)
    original_message = Column(Text, nullable=False)
    ai_intent = Column(String)
    ai_sentiment = Column(String)
    ai_summary = Column(Text)
    confidence_score = Column(Float, default=1.0)
    priority = Column(String, default="P3")
    feature_tag = Column(String, nullable=True)
    # Every status the code writes. Stored as plain text: a native Postgres enum only
    # accepted 5 of these, so auto-handled interactions failed to save.
    class StatusEnum(str, enum.Enum):
        PENDING = "Pending"
        PROCESSED = "Processed"
        ACTION_TAKEN = "Action_Taken"
        LOGGED = "Logged"
        ESCALATED = "Escalated"
        DRAFT_PENDING_APPROVAL = "Draft_Pending_Approval"
        RESOLVED = "Resolved"
        RESOLVED_BY_HUMAN = "Resolved_By_Human"
        RE_ROUTED = "Re_Routed"
        FAILED_AI_ANALYSIS = "Failed_AI_Analysis"
        SPAM = "Spam"

    class PriorityEnum(str, enum.Enum):
        P0 = "P0"
        P1 = "P1"
        P2 = "P2"
        P3 = "P3"

    status = Column(String, default=StatusEnum.PENDING.value)
    resolved_by = Column(String, nullable=True)
    resolution_note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    customer = relationship("Customer", back_populates="interactions")
    action_logs = relationship("ActionLog", back_populates="interaction")
    attachments = relationship("Attachment", back_populates="interaction")

class ActionLog(Base):
    __tablename__ = "action_logs"
    __table_args__ = (
        Index('ix_action_logs_interaction_id', 'interaction_id'),
    )

    id = Column(Integer, primary_key=True, index=True)
    interaction_id = Column(Integer, ForeignKey("interactions.id"))
    action_type = Column(String)
    outgoing_message = Column(Text, nullable=True)
    status = Column(String)  # Success | Failed
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    interaction = relationship("Interaction", back_populates="action_logs")


class Attachment(Base):
    __tablename__ = "attachments"

    id = Column(Integer, primary_key=True, index=True)
    interaction_id = Column(Integer, ForeignKey("interactions.id"))
    filename = Column(String)
    file_type = Column(String)
    size = Column(Integer)
    s3_key = Column(String)
    s3_url = Column(String)
    created_at = Column(DateTime, default=datetime.now(timezone.utc))

    interaction = relationship("Interaction", back_populates="attachments")
