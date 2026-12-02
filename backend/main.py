from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.logging import setup_logging, get_logger

setup_logging()
logger = get_logger(__name__)

import models

app = FastAPI(title="CX Flow API", description="Customer Experience Automation Platform")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from api.auth import router as auth_router
from api.ingestion import router as ingestion_router
from api.review import router as review_router
from api.customers import router as customers_router

app.include_router(auth_router, prefix="/api")
app.include_router(ingestion_router, prefix="/api")
app.include_router(review_router, prefix="/api")
app.include_router(customers_router, prefix="/api")

@app.get("/health")
def health_check():
    return {"status": "ok", "message": "CX Flow API is running."}

import asyncio
from models.database import SessionLocal
from models.interaction import Customer, Interaction, ActionLog
from services.gmail_service import fetch_unread_emails
from graph.workflow import app_graph

def sync_poll_and_process():
    try:
        emails = fetch_unread_emails()
    except Exception as e:
        logger.warning("Gmail polling skipped: %s", e)
        emails = []

    if emails:
        db = SessionLocal()
        try:
            for email_data in emails:
                try:
                    sender = email_data["sender"]
                    if "<" in sender and ">" in sender:
                        clean_email = sender.split("<")[1].split(">")[0]
                    else:
                        clean_email = sender

                    text = email_data["subject"] + "\n\n" + email_data["body"]
                    
                    customer = db.query(Customer).filter(Customer.email == clean_email).first()
                    if not customer:
                        customer = Customer(email=clean_email, name=sender.split("<")[0].strip())
                        db.add(customer)
                        db.commit()
                        db.refresh(customer)
                    
                    interaction = Interaction(
                        customer_id=customer.id,
                        channel="Gmail",
                        original_message=text
                    )
                    db.add(interaction)
                    db.commit()
                    db.refresh(interaction)
                    
                    for att_meta in email_data.get("attachments", []):
                        from models.attachment import Attachment
                        new_att = Attachment(
                            interaction_id=interaction.id,
                            filename=att_meta["filename"],
                            file_type=att_meta["file_type"],
                            size=att_meta["size"],
                            s3_key=att_meta["s3_key"],
                            s3_url=att_meta["s3_url"]
                        )
                        db.add(new_att)
                    db.commit()
                    
                    initial_state = {
                        "interaction_id": interaction.id,
                        "text": text,
                        "customer_email": clean_email,
                        "attachments": email_data.get("attachments", [])
                    }
                    final_state = app_graph.invoke(initial_state)
                    
                    interaction.ai_intent = final_state.get("intent")
                    interaction.ai_sentiment = final_state.get("sentiment")
                    interaction.confidence_score = final_state.get("confidence_score", 1.0)
                    interaction.priority = final_state.get("priority", "P3")
                    interaction.feature_tag = final_state.get("feature_tag")
                    interaction.is_spam = final_state.get("is_spam", False)
                    interaction.status = final_state.get("status", "Processed")
                    db.commit()
                    
                    action_log = ActionLog(
                        interaction_id=interaction.id,
                        action_type=final_state.get("action_type"),
                        outgoing_message=final_state.get("outgoing_message"),
                        status="Success"
                    )
                    db.add(action_log)
                    db.commit()
                    logger.info("Processed email from %s -> intent: %s", clean_email, interaction.ai_intent)
                
                except Exception as ai_err:
                    logger.exception("AI pipeline error for %s: %s", email_data.get('sender'), ai_err)
                    # Attempt to log failure if interaction was created
                    try:
                        if 'interaction' in locals() and interaction.id:
                            interaction.ai_intent = "Pipeline_Error"
                            interaction.ai_sentiment = "Pipeline_Error"
                            interaction.status = "Failed_AI_Analysis"
                            db.commit()
                            
                            action_log = ActionLog(
                                interaction_id=interaction.id,
                                action_type="System_Alert",
                                outgoing_message=f"System failed to process interaction due to AI engine failure: {ai_err}",
                                status="Failed"
                            )
                            db.add(action_log)
                            db.commit()
                    except Exception as fallback_err:
                        logger.error("Failed to save fallback error state: %s", fallback_err)
                        db.rollback()
                    
        finally:
            db.close()

async def gmail_polling_task():
    logger.info("Started background Gmail polling task (every %ss)", settings.gmail_poll_interval_seconds)
    while True:
        try:
            await asyncio.to_thread(sync_poll_and_process)
        except Exception as e:
            logger.exception("Error in Gmail polling loop: %s", e)

        await asyncio.sleep(settings.gmail_poll_interval_seconds)

@app.on_event("startup")
async def startup_event():
    if settings.gmail_enabled:
        asyncio.create_task(gmail_polling_task())
    else:
        logger.info("Gmail polling disabled (GMAIL_ENABLED=false)")
