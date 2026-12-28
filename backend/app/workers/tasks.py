"""The slow work, done outside the API."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import structlog
from arq import ArqRedis
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.graph import STEPS, RunGraph, run_config
from app.db.models import Run, RunStatus
from app.services.event_service import record_event

log = structlog.get_logger()

RUN_TIMEOUT_SECONDS = 20 * 60


async def execute_run(ctx: dict[str, Any], run_id_text: str) -> None:
    """Run the workflow. If an earlier attempt was interrupted, continue where it stopped."""
    run_id = UUID(run_id_text)
    redis: ArqRedis = ctx["redis"]  # arq puts its own connection here
    structlog.contextvars.bind_contextvars(run_id=run_id_text)

    async with AsyncSession(ctx["engine"], expire_on_commit=False) as db:
        run = await db.get(Run, run_id)
        if run is None or run.status in (RunStatus.COMPLETED, RunStatus.FAILED):
            log.info("run_skipped")
            return
        try:
            async with asyncio.timeout(RUN_TIMEOUT_SECONDS):
                await _stream_graph(ctx["graph"], db, redis, run_id)
        except Exception as exc:
            log.error("run_failed", error_type=type(exc).__name__)
            await db.rollback()
            code, message = (
                "INTERNAL_ERROR",
                "Something went wrong with this run. Please try again.",
            )
            await record_event(
                db,
                redis,
                run_id,
                "failed",
                {"code": code, "message": message},
                status=RunStatus.FAILED,
                current_step=None,
                error_code=code,
                error_message=message,
                completed_at=datetime.now(UTC),
            )
            raise  # so the worker logs the details


async def _stream_graph(graph: RunGraph, db: AsyncSession, redis: ArqRedis, run_id: UUID) -> None:
    config = run_config(run_id)
    # A saved checkpoint means an earlier attempt got somewhere. Passing None says "continue".
    checkpoint = await graph.aget_state(config)
    resuming = bool(checkpoint.values)
    log.info("run_started", resuming=resuming)
    await record_event(
        db, redis, run_id, "resumed" if resuming else "started", {}, status=RunStatus.RUNNING
    )

    stream: AsyncIterator[Any] = graph.astream(
        None if resuming else {"steps_done": []},
        config,
        stream_mode=["custom", "updates"],
        durability="sync",  # save each checkpoint before starting the next step
    )
    async for mode, chunk in stream:
        if mode == "custom":
            step = chunk["step_started"]
            await record_event(db, redis, run_id, "step_started", {"step": step}, current_step=step)
        else:
            for step in chunk:
                percent = round(100 * (STEPS.index(step) + 1) / len(STEPS))
                await record_event(
                    db, redis, run_id, "step_completed", {"step": step}, progress_pct=percent
                )

    result = dict((await graph.aget_state(config)).values)
    await record_event(
        db,
        redis,
        run_id,
        "completed",
        {},
        status=RunStatus.COMPLETED,
        current_step=None,
        progress_pct=100,
        result=result,
        completed_at=datetime.now(UTC),
    )
    log.info("run_completed")
