from loguru import logger
from sqlalchemy.orm import Session

from app.db.schemas import ActionLog, Customer, Interaction
from app.gmail.client import send_email
from app.review.models import ResolveRequest

DECISIONS = ("approve", "self_resolved", "reject")


class EmailSendError(Exception):
    pass


class NoCustomerEmail(Exception):
    pass


def resolve(db: Session, interaction: Interaction, req: ResolveRequest, resolved_by: str) -> None:
    """Apply a reviewer's decision to an interaction and record it in the action log."""
    customer = db.query(Customer).filter(Customer.id == interaction.customer_id).first()

    if req.decision == "approve":
        message_to_send = req.edited_message
        if not message_to_send:
            existing_log = db.query(ActionLog).filter(ActionLog.interaction_id == interaction.id).first()
            message_to_send = existing_log.outgoing_message if existing_log else "Thank you for reaching out."

        if not (customer and customer.email and "@" in customer.email):
            raise NoCustomerEmail("Customer has no valid email address; use self-resolve instead.")

        interaction.status = "Resolved"
        interaction.resolved_by = resolved_by
        action_log = ActionLog(
            interaction_id=interaction.id,
            action_type="Human_Approved_Send",
            outgoing_message=message_to_send,
            status="Success",
        )
        db.add(action_log)
        db.commit()

        try:
            sent = send_email(customer.email, "Re: Your Recent Request", message_to_send)
            if sent is None:
                raise RuntimeError("Gmail did not accept the message")
        except Exception as e:
            logger.error(f"Failed to send approved email to {customer.email}: {e}")
            action_log.status = "Email_Failed"
            db.commit()
            raise EmailSendError(str(e)) from e

    elif req.decision == "self_resolved":
        interaction.status = "Resolved_By_Human"
        interaction.resolved_by = resolved_by
        interaction.resolution_note = req.resolution_note or "Resolved manually by agent."
        db.add(ActionLog(
            interaction_id=interaction.id,
            action_type="Human_Self_Resolved",
            outgoing_message=req.resolution_note or "Resolved manually by agent.",
            status="Success",
        ))
        db.commit()

    else:
        interaction.status = "Re_Routed"
        interaction.resolved_by = resolved_by
        interaction.resolution_note = req.resolution_note or f"Rejected and re-routed to: {req.reassign_to}"
        db.add(ActionLog(
            interaction_id=interaction.id,
            action_type=f"Human_Rejected_ReRouted_To_{req.reassign_to or 'Manual'}",
            outgoing_message=req.resolution_note or "Human rejected AI classification.",
            status="Success",
        ))
        db.commit()
