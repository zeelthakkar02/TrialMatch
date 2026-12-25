"""live = the process is up. ready = it can also reach what it depends on."""

import asyncio
from collections.abc import Awaitable
from http import HTTPStatus

import structlog
from fastapi import APIRouter, Request
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.errors import AppError

router = APIRouter(prefix="/health", tags=["health"])
log = structlog.get_logger()

CHECK_TIMEOUT_SECONDS = 2


async def _ping_database(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))


async def _ping_redis(redis: Redis) -> None:
    await redis.ping()


async def _is_up(name: str, check: Awaitable[None]) -> bool:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            await check
    except Exception as exc:  # any failure means "not ready"
        log.warning("dependency_down", dependency=name, error_type=type(exc).__name__)
        return False
    return True


@router.get("/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def ready(request: Request) -> dict[str, str]:
    results = await asyncio.gather(
        _is_up("database", _ping_database(request.app.state.engine)),
        _is_up("redis", _ping_redis(request.app.state.redis)),
    )
    if not all(results):
        raise AppError(
            "NOT_READY",
            HTTPStatus.SERVICE_UNAVAILABLE,
            "TrialMatch is starting up. Try again soon.",
        )
    return {"status": "ok"}
