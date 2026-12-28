"""The slow work, done outside the API."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import structlog
from arq import ArqRedis
from langgraph.types import Command
from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.ai.graph import STEPS, RunGraph, RunState, run_config
from app.db.models import Run, RunStatus
from app.services.event_service import record_event
from app.services.run_service import NEEDS_WORKER, enqueue

log = structlog.get_logger()

RUN_TIMEOUT_SECONDS = 20 * 60
HEARTBEAT_SECONDS = 10
MAX_ATTEMPTS = 5  # to get past one step


class LeaseLostError(Exception):
    """The run was cancelled, or another worker took it over. Stop without touching it."""


@dataclass(frozen=True)
class Lease:
    """Proof that this attempt owns the run. See `Run.lease_id`."""

    run_id: UUID
    id: UUID


async def execute_run(ctx: dict[str, Any], run_id_text: str) -> None:
    """Run the workflow. If an earlier attempt was interrupted, continue where it stopped."""
    run_id = UUID(run_id_text)
    engine: AsyncEngine = ctx["engine"]
    redis: ArqRedis = ctx["redis"]  # arq puts its own connection here
    structlog.contextvars.bind_contextvars(run_id=run_id_text)

    async with AsyncSession(engine, expire_on_commit=False) as db:
        run = await _claim(db, redis, run_id)
        if run is None or run.lease_id is None:
            log.info("run_skipped")
            return
        lease = Lease(run_id, run.lease_id)
        if run.attempts > MAX_ATTEMPTS:
            log.error("run_gave_up", attempts=MAX_ATTEMPTS)
            message = "This run was interrupted too many times. Please start a new one."
            await _fail(db, redis, lease, "TOO_MANY_ATTEMPTS", message)
            return

        work = asyncio.create_task(_stream_graph(ctx["graph"], db, redis, lease, run.answers))
        heartbeat = asyncio.create_task(_keep_lease(engine, lease))
        try:
            done, _ = await asyncio.wait(
                {work, heartbeat},
                timeout=RUN_TIMEOUT_SECONDS,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if not done:
                raise TimeoutError
            for task in done:
                task.result()  # raises what the task raised
        except LeaseLostError:
            log.info("run_lost")
        except asyncio.CancelledError:  # this worker is shutting down
            await _stop(work, heartbeat)
            await _release(engine, lease)
            raise
        except Exception as exc:
            log.error("run_failed", error_type=type(exc).__name__)
            await _stop(work, heartbeat)  # they share our database session
            await db.rollback()
            message = "Something went wrong with this run. Please try again."
            await _fail(db, redis, lease, "INTERNAL_ERROR", message)
            raise  # so the worker logs the details
        finally:
            await _stop(work, heartbeat)


async def recover_runs(ctx: dict[str, Any]) -> None:
    """Queue every run that needs a worker. This rescues runs whose worker or queue entry died."""
    async with AsyncSession(ctx["engine"]) as db:
        runs = (await db.scalars(select(Run).where(NEEDS_WORKER))).all()
    for run in runs:
        await enqueue(ctx["redis"], run)


async def _claim(db: AsyncSession, redis: ArqRedis, run_id: UUID) -> Run | None:
    """Become the owner of a run, unless it is finished, paused or has a living owner."""
    run = await db.get(Run, run_id)
    if run is None:
        return None
    claimed = await record_event(
        db,
        redis,
        run_id,
        "resumed" if run.last_event_seq else "started",
        {},
        NEEDS_WORKER,
        status=RunStatus.RUNNING,
        lease_id=uuid4(),
        heartbeat_at=func.now(),
        attempts=Run.attempts + 1,
    )
    if not claimed:
        return None
    await db.refresh(run)
    return run


async def _keep_lease(engine: AsyncEngine, lease: Lease) -> None:
    """Show that this worker is alive, and notice when the run isn't ours any more."""
    while True:
        await asyncio.sleep(HEARTBEAT_SECONDS)
        try:
            async with AsyncSession(engine) as db:
                still_ours = await db.scalar(
                    update(Run)
                    .where(Run.id == lease.run_id, Run.lease_id == lease.id)
                    .values(heartbeat_at=func.now())
                    .returning(Run.id)
                )
                await db.commit()
        except (SQLAlchemyError, OSError) as exc:  # maybe a short outage, so try again
            log.warning("heartbeat_failed", error_type=type(exc).__name__)
            continue
        if still_ours is None:
            raise LeaseLostError


async def _release(engine: AsyncEngine, lease: Lease) -> None:
    """Let another worker continue right away, instead of after the heartbeat timeout."""
    async with AsyncSession(engine) as db:
        await db.execute(
            update(Run)
            .where(Run.id == lease.run_id, Run.lease_id == lease.id)
            .values(lease_id=None, heartbeat_at=None)
        )
        await db.commit()


async def _stop(*tasks: asyncio.Task[None]) -> None:
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


async def _record(
    db: AsyncSession,
    redis: ArqRedis,
    lease: Lease,
    event_type: str,
    payload: dict[str, Any],
    **changes: Any,
) -> None:
    if not await record_event(
        db, redis, lease.run_id, event_type, payload, Run.lease_id == lease.id, **changes
    ):
        raise LeaseLostError


async def _fail(db: AsyncSession, redis: ArqRedis, lease: Lease, code: str, message: str) -> None:
    await record_event(
        db,
        redis,
        lease.run_id,
        "failed",
        {"code": code, "message": message},
        Run.lease_id == lease.id,
        status=RunStatus.FAILED,
        lease_id=None,
        current_step=None,
        error_code=code,
        error_message=message,
        completed_at=datetime.now(UTC),
    )


async def _stream_graph(
    graph: RunGraph,
    db: AsyncSession,
    redis: ArqRedis,
    lease: Lease,
    answers: dict[str, str] | None,
) -> None:
    config = run_config(lease.run_id)
    checkpoint = await graph.aget_state(config)
    graph_input: RunState | Command[Any] | None
    if not checkpoint.values:
        graph_input = {"steps_done": []}
    elif checkpoint.interrupts and answers:
        graph_input = Command(resume=answers)
    else:
        graph_input = None  # "continue from the checkpoint"
    log.info("run_started", resuming=bool(checkpoint.values))

    stream: AsyncIterator[Any] = graph.astream(
        graph_input,
        config,
        stream_mode=["custom", "updates"],
        durability="sync",  # save each checkpoint before starting the next step
    )
    async for mode, chunk in stream:
        if mode == "custom":
            step = chunk["step_started"]
            await _record(db, redis, lease, "step_started", {"step": step}, current_step=step)
        elif "__interrupt__" in chunk:
            questions = chunk["__interrupt__"][0].value
            await _record(
                db,
                redis,
                lease,
                "awaiting_input",
                {"questions": questions},
                status=RunStatus.AWAITING_INPUT,
                lease_id=None,  # nobody works on it while it waits
                attempts=0,
                questions=questions,
                answers=None,
            )
            return
        else:
            for step in chunk:
                percent = round(100 * (STEPS.index(step) + 1) / len(STEPS))
                await _record(
                    db,
                    redis,
                    lease,
                    "step_completed",
                    {"step": step},
                    progress_pct=percent,
                    attempts=0,
                )

    result = dict((await graph.aget_state(config)).values)
    await _record(
        db,
        redis,
        lease,
        "completed",
        {},
        status=RunStatus.COMPLETED,
        lease_id=None,
        current_step=None,
        progress_pct=100,
        result=result,
        completed_at=datetime.now(UTC),
    )
    log.info("run_completed")
