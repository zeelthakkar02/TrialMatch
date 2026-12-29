"""Builds the API: connections, middleware, error handlers and routes."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from arq import ArqRedis
from fastapi import APIRouter, Depends, FastAPI
from sqlalchemy.ext.asyncio import create_async_engine

from app.api.v1 import auth, health, runs, trials
from app.core.config import Settings, get_settings
from app.core.deps import check_origin
from app.core.errors import register_error_handlers
from app.core.logging import RequestContextMiddleware, configure_logging
from app.integrations import ctgov_client


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Open shared connections once at startup and close them at shutdown."""
    settings: Settings = app.state.settings
    app.state.engine = create_async_engine(str(settings.database_url), pool_pre_ping=True)
    app.state.redis = ArqRedis.from_url(str(settings.redis_url))
    app.state.http = httpx.AsyncClient(base_url=ctgov_client.BASE_URL, timeout=ctgov_client.TIMEOUT)
    yield
    await app.state.http.aclose()
    await app.state.redis.aclose()
    await app.state.engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="TrialMatch API", lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)

    v1 = APIRouter(prefix="/api/v1", dependencies=[Depends(check_origin)])
    v1.include_router(health.router)
    v1.include_router(auth.router)
    v1.include_router(runs.router)
    v1.include_router(trials.router)
    app.include_router(v1)
    return app
