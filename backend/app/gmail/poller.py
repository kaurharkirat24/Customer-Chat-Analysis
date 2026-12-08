import asyncio

from loguru import logger

from app.core.config import settings
from app.db.database import SessionLocal
from app.gmail.client import fetch_unread_emails
from app.gmail.utils import parse_sender
from app.interactions.handler import process_incoming


def sync_poll_and_process():
    try:
        emails = fetch_unread_emails()
    except Exception as e:
        logger.warning(f"Gmail polling skipped: {e}")
        return

    if not emails:
        return

    db = SessionLocal()
    try:
        for email_data in emails:
            email, name = parse_sender(email_data["sender"])
            try:
                process_incoming(
                    db,
                    email=email,
                    name=name,
                    text=email_data["subject"] + "\n\n" + email_data["body"],
                    channel="Gmail",
                    attachments=email_data.get("attachments", []),
                )
            except Exception as e:
                logger.exception(f"Failed to save email from {email}: {type(e).__name__}: {e}")
                db.rollback()
    finally:
        db.close()


async def gmail_polling_task():
    logger.info(f"Started background Gmail polling task (every {settings.gmail_poll_interval_seconds}s)")
    while True:
        try:
            await asyncio.to_thread(sync_poll_and_process)
        except Exception as e:
            logger.exception(f"Error in Gmail polling loop: {type(e).__name__}: {e}")

        await asyncio.sleep(settings.gmail_poll_interval_seconds)
