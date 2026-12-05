"""FastAPI 应用工厂与生命周期管理。"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.health import router as health_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.request_context import new_request_id, set_request_id
from app.core.state import AppState, state_holder
from app.infrastructure.db import create_engine, create_session_factory
from app.infrastructure.redis_client import create_redis_client
from app.infrastructure.storage import build_storage


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    redis_client = create_redis_client(settings.redis_url)
    storage = build_storage(settings.storage_backend, settings.storage_root)
    state_holder.current = AppState(
        settings=settings,
        engine=engine,
        session_factory=session_factory,
        redis=redis_client,
        storage=storage,
    )
    app.state.logger = logging.getLogger("construction_pm")
    app.state.logger.info("api startup complete env=%s", settings.app_env)
    try:
        yield
    finally:
        await redis_client.aclose()
        await engine.dispose()
        app.state.logger.info("api shutdown complete")


def create_app(settings: Settings | None = None) -> FastAPI:
    """应用工厂。测试可传入独立 Settings 构造应用。"""
    app = FastAPI(
        title="Construction PM API",
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs",
        openapi_url="/api/v1/openapi.json",
    )
    effective_settings = settings or get_settings()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=effective_settings.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or new_request_id()
        set_request_id(request_id)
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    register_exception_handlers(app)
    app.include_router(health_router, prefix="/api/v1")
    return app


app = create_app()
