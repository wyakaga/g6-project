"""Main API router combining versioned endpoints."""

from fastapi import APIRouter, Depends

from app.api.v1.ctb.auth import role
from app.api.v1.ctb.routes_auth import router as auth_router
from app.api.v1.ctb.routes_chat import router as chat_router
from app.api.v1.ctb.routes_closings import router as closings_router
from app.api.v1.ctb.routes_ingest import router as ingest_router
from app.api.v1.ctb.routes_observability import router as observability_router
from app.api.v1.ctb.routes_read import router as read_router
from app.api.v1.ctb.routes_settings import router as settings_router
from app.api.v1.ctb.routes_wiki import router as wiki_router

api_router = APIRouter()

api_router.include_router(auth_router, prefix="/v1")
for engine_router in (
    read_router,
    ingest_router,
    closings_router,
    chat_router,
    settings_router,
    wiki_router,
    observability_router,
):
    api_router.include_router(
        engine_router,
        prefix="/v1",
        dependencies=[Depends(role)],
    )
