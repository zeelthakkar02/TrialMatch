import asyncio
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import pytest
from alembic.config import Config
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.graph import STEPS, build_graph, run_config
from app.db.models import Run, RunEvent, RunStatus, User
from app.workers.settings import checkpoint_pool
from app.workers.tasks import execute_run

pytestmark = pytest.mark.anyio


@pytest.fixture
async def ctx(alembic_config: Config, db: AsyncSession) -> AsyncIterator[dict[str, Any]]:
    """What the worker gives each job, with instant steps and real saved checkpoints."""
    async with checkpoint_pool(alembic_config.attributes["database_url"]) as pool:
        checkpointer = AsyncPostgresSaver(pool)
        await checkpointer.setup()
        yield {"engine": db.bind, "graph": build_graph(checkpointer, step_seconds=0)}


@pytest.fixture
async def run(db: AsyncSession) -> Run:
    user = User(email="maria@example.com", password_hash="hash")
    db.add(user)
    await db.flush()
    run = Run(user_id=user.id, idempotency_key="click-1")
    db.add(run)
    await db.commit()
    return run


async def _events(db: AsyncSession, run: Run) -> list[tuple[int, str, str | None]]:
    rows = await db.scalars(
        select(RunEvent).where(RunEvent.run_id == run.id).order_by(RunEvent.seq)
    )
    return [(row.seq, row.type, row.payload.get("step")) for row in rows]


async def test_a_run_finishes_and_records_every_step(
    ctx: dict[str, Any], db: AsyncSession, run: Run
) -> None:
    await execute_run(ctx, str(run.id))
    await db.refresh(run)

    assert (run.status, run.progress_pct) == (RunStatus.COMPLETED, 100)
    assert run.result == {"steps_done": list(STEPS)}
    assert await _events(db, run) == [
        (1, "started", None),
        (2, "step_started", "read_note"),
        (3, "step_completed", "read_note"),
        (4, "step_started", "find_trials"),
        (5, "step_completed", "find_trials"),
        (6, "step_started", "write_report"),
        (7, "step_completed", "write_report"),
        (8, "completed", None),
    ]


async def test_an_interrupted_run_continues_without_repeating_finished_steps(
    ctx: dict[str, Any], db: AsyncSession, run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0

    async def hang_in_second_step(_seconds: float) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            await asyncio.Event().wait()  # never finishes

    with monkeypatch.context() as patch:
        patch.setattr("app.ai.graph.asyncio", SimpleNamespace(sleep=hang_in_second_step))
        job = asyncio.create_task(execute_run(ctx, str(run.id)))
        async with asyncio.timeout(10):
            while (4, "step_started", "find_trials") not in await _events(db, run):  # noqa: ASYNC110
                await asyncio.sleep(0.01)
        job.cancel()  # what the worker does to its jobs when it shuts down
        with pytest.raises(asyncio.CancelledError):
            await job
    await db.refresh(run)
    assert (run.status, run.progress_pct) == (RunStatus.RUNNING, 33)

    await execute_run(ctx, str(run.id))  # the queue gives the job to a worker again
    await db.refresh(run)

    assert run.status == RunStatus.COMPLETED
    assert run.result == {"steps_done": list(STEPS)}
    events = await _events(db, run)
    assert events.count((3, "step_completed", "read_note")) == 1
    assert [step for _, kind, step in events if kind == "step_started"] == [
        "read_note",
        "find_trials",  # interrupted here
        "find_trials",  # so only this step starts again
        "write_report",
    ]


async def test_a_failure_is_recorded_without_leaking_details(
    ctx: dict[str, Any], db: AsyncSession, run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("secret database password")

    monkeypatch.setattr(CompiledStateGraph, "astream", broken)
    with pytest.raises(RuntimeError):
        await execute_run(ctx, str(run.id))
    await db.refresh(run)

    assert (run.status, run.error_code) == (RunStatus.FAILED, "INTERNAL_ERROR")
    assert run.error_message is not None and "secret" not in run.error_message


async def test_a_finished_run_is_not_run_again(
    ctx: dict[str, Any], db: AsyncSession, run: Run
) -> None:
    await execute_run(ctx, str(run.id))
    before = await _events(db, run)
    await execute_run(ctx, str(run.id))
    assert await _events(db, run) == before


async def test_stopping_after_the_last_step_still_completes_the_run(
    ctx: dict[str, Any], db: AsyncSession, run: Run
) -> None:
    # Every step is checkpointed, but the worker stopped before updating the run.
    await ctx["graph"].ainvoke({"steps_done": []}, run_config(run.id))

    await execute_run(ctx, str(run.id))
    await db.refresh(run)
    assert run.status == RunStatus.COMPLETED
    assert run.result == {"steps_done": list(STEPS)}
