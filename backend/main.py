import asyncio

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.core.config import settings
from app.db.init_db import init_db
from app.gmail.poller import gmail_polling_task
from api.auth import router as auth_router
from api.customers import router as customers_router
from api.ingestion import router as interactions_router
from api.review import router as review_router

app = FastAPI(title="CX Flow API", description="Customer Experience Automation Platform")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api")
app.include_router(interactions_router, prefix="/api")
app.include_router(review_router, prefix="/api")
app.include_router(customers_router, prefix="/api")


@app.get("/health")
def health_check():
    return {"status": "ok", "message": "CX Flow API is running."}


@app.on_event("startup")
async def startup_event():
    init_db()
    if settings.gmail_enabled:
        asyncio.create_task(gmail_polling_task())
    else:
        logger.info("Gmail polling disabled (GMAIL_ENABLED=false)")
