from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.engine_settings import Settings, settings as load_settings

from .auth import role
from .jobs import AppContext


def get_ctx(request: Request) -> AppContext:
    return request.app.state.ctx


def create_app(settings: Settings | None = None) -> FastAPI:
    s = settings or load_settings()
    if s.auth_disabled and s.environment.lower() in ("production", "prod"):
        raise RuntimeError(
            "CTB_AUTH_DISABLED tidak boleh aktif saat environment production"
        )
    ctx = AppContext(s)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        ctx.close()

    app = FastAPI(
        title="close-the-books",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.state.ctx = ctx
    origins = os.environ.get(
        "CTB_UI_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    ).split(",")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in origins if o.strip()],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from .routes_auth import router as auth_router
    from .routes_chat import router as chat_router
    from .routes_closings import router as closings_router
    from .routes_ingest import router as ingest_router
    from .routes_observability import router as observability_router
    from .routes_read import router as read_router
    from .routes_settings import router as settings_router
    from .routes_wiki import router as wiki_router

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True, "auth_disabled": s.auth_disabled}

    app.include_router(auth_router, prefix="/api")
    for router in (
        read_router,
        ingest_router,
        closings_router,
        chat_router,
        settings_router,
        wiki_router,
        observability_router,
    ):
        app.include_router(router, prefix="/api", dependencies=[Depends(role)])
    return app
