"""FastAPI application factory and entry point."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan context manager for startup and shutdown hooks.

    Args:
        app: The FastAPI application instance.

    Yields:
        None when startup completes.
    """
    from app.api.v1.ctb.jobs import AppContext
    from app.engine_settings import settings as engine_settings

    app.state.ctx = AppContext(engine_settings())
    try:
        yield
    finally:
        app.state.ctx.close()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application.

    Returns:
        Configured FastAPI application instance.
    """
    app = FastAPI(
        title="Ledger Lokality API",
        version="0.1.0",
        description=(
            "Financial recap and Close-the-Books backend for "
            "PT Lokal Komoditi Indonesia"
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=r"^https:\/\/.*(\.onrender\.com|\.vercel\.app)$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix="/api")

    @app.get("/health", tags=["Health"])
    async def health_check() -> dict[str, str]:
        """Health check endpoint.

        Returns:
            Dict containing application status and environment.
        """
        return {"status": "ok", "environment": settings.environment}

    return app


app = create_app()
