"""Main API router combining versioned endpoints."""

from fastapi import APIRouter

from app.api.v1 import chat, ingest, reconciliation, transactions

api_router = APIRouter()

api_router.include_router(
    transactions.router, prefix="/v1/transactions", tags=["Transactions"]
)
api_router.include_router(
    reconciliation.router, prefix="/v1/reconciliation", tags=["Reconciliation"]
)
api_router.include_router(chat.router, prefix="/v1/chat", tags=["Chat"])
api_router.include_router(ingest.router, prefix="/v1/ingest", tags=["Ingest"])
