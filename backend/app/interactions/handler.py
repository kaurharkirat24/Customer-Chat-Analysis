from loguru import logger
from sqlalchemy.orm import Session

from app.db.schemas import ActionLog, Attachment, Customer, Interaction
from app.gmail.client import send_email
from app.graph import app_graph


def process_incoming(
    db: Session,
    *,
    email: str,
    name: str,
    text: str,
    channel: str,
    attachments: list | None = None,
    send_replies: bool = True,
) -> tuple[Interaction, ActionLog]:
    """Save the message, run the AI workflow and store its result.
    If the workflow fails, the interaction is marked Failed_AI_Analysis instead of raising."""
    attachments = attachments or []

    customer = db.query(Customer).filter(Customer.email == email).first()
    if not customer:
        customer = Customer(email=email, name=name)
        db.add(customer)
        db.commit()
        db.refresh(customer)

    interaction = Interaction(customer_id=customer.id, channel=channel, original_message=text)
    db.add(interaction)
    db.commit()
    db.refresh(interaction)

    for att in attachments:
        db.add(Attachment(
            interaction_id=interaction.id,
            filename=att["filename"],
            file_type=att["file_type"],
            size=att["size"],
            s3_key=att["s3_key"],
            s3_url=att["s3_url"],
        ))
    db.commit()

    try:
        final_state = app_graph.invoke({
            "interaction_id": interaction.id,
            "text": text,
            "customer_email": email if send_replies else None,
            "attachments": attachments,
        })

        interaction.ai_intent = final_state.get("intent")
        interaction.ai_sentiment = final_state.get("sentiment")
        interaction.confidence_score = final_state.get("confidence_score", 1.0)
        interaction.priority = final_state.get("priority", "P3")
        interaction.feature_tag = final_state.get("feature_tag")
        interaction.is_spam = final_state.get("is_spam", False)
        interaction.status = final_state.get("status", "Processed")

        action_log = ActionLog(
            interaction_id=interaction.id,
            action_type=final_state.get("action_type"),
            outgoing_message=final_state.get("outgoing_message"),
            status="Success",
        )
        db.add(action_log)
        db.commit()

        pending = final_state.get("pending_email")
        if pending:
            try:
                sent = send_email(pending["to"], pending["subject"], pending["body"])
                if sent is None:
                    raise RuntimeError("Gmail did not accept the message")
            except Exception as e:
                logger.error(f"Failed to send email after commit: {e}")
                action_log.status = "Email_Failed"
                db.commit()

        logger.info(f"Processed message from {email} -> intent: {interaction.ai_intent}")

    except Exception as e:
        logger.exception(f"AI pipeline error for {email}: {type(e).__name__}: {e}")
        db.rollback()

        interaction.ai_intent = "Pipeline_Error"
        interaction.ai_sentiment = "Pipeline_Error"
        interaction.status = "Failed_AI_Analysis"

        action_log = ActionLog(
            interaction_id=interaction.id,
            action_type="System_Alert",
            outgoing_message=f"System failed to process interaction due to AI engine failure: {e}",
            status="Failed",
        )
        db.add(action_log)
        db.commit()

    return interaction, action_log
