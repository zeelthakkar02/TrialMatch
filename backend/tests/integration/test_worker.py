import asyncio
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.graph import run_config
from app.db.models import Run, RunEvent, RunStatus
from app.services.run_service import cancel_run
from app.workers import tasks
from app.workers.tasks import execute_run, recover_runs
from tests.integration.conftest import RESULT, answer, execute_to_the_end

pytestmark = pytest.mark.anyio


async def _events(db: AsyncSession, run: Run) -> list[tuple[int, str, str | None]]:
    rows = await db.scalars(
        select(RunEvent).where(RunEvent.run_id == run.id).order_by(RunEvent.seq)
    )
    return [(row.seq, row.type, row.payload.get("step")) for row in rows]


async def _start_and_hang(
    ctx: dict[str, Any], db: AsyncSession, run: Run, monkeypatch: pytest.MonkeyPatch
) -> asyncio.Task[None]:
    """A worker that finished the first step and is busy with the second one."""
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
    await db.refresh(run)
    return job


async def _stop_worker(job: asyncio.Task[None]) -> None:
    job.cancel()  # what the worker does to its jobs when it shuts down
    with suppress(asyncio.CancelledError):
        await job


async def _queued(ctx: dict[str, Any]) -> list[str]:
    return [job.decode() for job in await ctx["redis"].zrange("arq:queue", 0, -1)]


async def test_a_run_pauses_for_an_answer_and_records_every_step(
    ctx: dict[str, Any], db: AsyncSession, run: Run
) -> None:
    await execute_run(ctx, str(run.id))
    await db.refresh(run)
    assert (run.status, run.progress_pct, run.lease_id) == (RunStatus.AWAITING_INPUT, 50, None)
    assert run.questions is not None and run.questions[0]["id"] == "heart_failure"

    await execute_run(ctx, str(run.id))  # without an answer there is nothing to do
    await answer(db, run)
    await execute_run(ctx, str(run.id))
    await db.refresh(run)

    assert (run.status, run.progress_pct) == (RunStatus.COMPLETED, 100)
    assert run.result == RESULT
    assert await _events(db, run) == [
        (1, "started", None),
        (2, "step_started", "read_note"),
        (3, "step_completed", "read_note"),
        (4, "step_started", "find_trials"),
        (5, "step_completed", "find_trials"),
        (6, "step_started", "ask_question"),
        (7, "awaiting_input", None),
        (8, "resumed", None),
        (9, "step_started", "ask_question"),
        (10, "step_completed", "ask_question"),
        (11, "step_started", "write_report"),
        (12, "step_completed", "write_report"),
        (13, "completed", None),
    ]


async def test_a_restarted_worker_continues_without_repeating_finished_steps(
    ctx: dict[str, Any], db: AsyncSession, run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = await _start_and_hang(ctx, db, run, monkeypatch)
    await _stop_worker(job)
    await db.refresh(run)
    assert (run.status, run.progress_pct, run.lease_id) == (RunStatus.RUNNING, 25, None)

    await execute_to_the_end(ctx, db, run)  # the queue gives the job to a worker again

    assert run.result == RESULT
    events = await _events(db, run)
    assert events.count((3, "step_completed", "read_note")) == 1
    assert [step for _, kind, step in events if kind == "step_started"] == [
        "read_note",
        "find_trials",  # interrupted here
        "find_trials",  # so only this step starts again
        "ask_question",
        "ask_question",  # once to ask, once to read the answer
        "write_report",
    ]


async def test_a_run_is_rescued_only_when_its_worker_is_silent(
    ctx: dict[str, Any], db: AsyncSession, run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    killed = await _start_and_hang(ctx, db, run, monkeypatch)  # it never gets to clean up
    before = await _events(db, run)
    await recover_runs(ctx)
    await execute_run(ctx, str(run.id))
    assert await _queued(ctx) == []
    assert await _events(db, run) == before  # its worker is alive, so nobody else may start

    run.heartbeat_at = datetime.now(UTC) - timedelta(seconds=61)
    await db.commit()
    await recover_runs(ctx)
    await recover_runs(ctx)
    assert await _queued(ctx) == [f"{run.id}:4"]  # once, under a new ID
    await execute_to_the_end(ctx, db, run)
    assert run.result == RESULT

    after = await _events(db, run)
    await _stop_worker(killed)  # the old worker wakes up, but the run isn't its own any more
    assert await _events(db, run) == after


async def test_a_run_missing_from_the_queue_is_queued_again(ctx: dict[str, Any], run: Run) -> None:
    await recover_runs(ctx)
    assert await _queued(ctx) == [f"{run.id}:0"]


async def test_a_run_that_keeps_stopping_is_marked_as_failed(
    ctx: dict[str, Any], db: AsyncSession, run: Run
) -> None:
    run.status, run.attempts, run.last_event_seq = RunStatus.RUNNING, 5, 9
    await db.commit()
    await execute_run(ctx, str(run.id))
    await db.refresh(run)
    assert (run.status, run.error_code) == (RunStatus.FAILED, "TOO_MANY_ATTEMPTS")


async def test_finishing_a_step_resets_the_attempts(
    ctx: dict[str, Any], db: AsyncSession, run: Run
) -> None:
    run.attempts = 4
    await db.commit()
    await execute_run(ctx, str(run.id))
    await db.refresh(run)
    assert (run.status, run.attempts) == (RunStatus.AWAITING_INPUT, 0)


async def test_cancelling_stops_the_worker(
    ctx: dict[str, Any], db: AsyncSession, run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tasks, "HEARTBEAT_SECONDS", 0.05)
    job = await _start_and_hang(ctx, db, run, monkeypatch)
    await cancel_run(db, ctx["redis"], run.user_id, run.id)
    async with asyncio.timeout(5):
        await job  # the next heartbeat notices, and the job ends by itself
    await db.refresh(run)
    assert run.status == RunStatus.CANCELLED
    assert (await _events(db, run))[-1] == (5, "cancelled", None)


async def test_a_worker_that_lost_the_run_cannot_change_it(
    ctx: dict[str, Any], db: AsyncSession, run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def someone_else_takes_over(_seconds: float) -> None:
        await db.execute(update(Run).values(lease_id=uuid4()))
        await db.commit()

    monkeypatch.setattr("app.ai.graph.asyncio", SimpleNamespace(sleep=someone_else_takes_over))
    await execute_run(ctx, str(run.id))
    assert await _events(db, run) == [(1, "started", None), (2, "step_started", "read_note")]


async def test_a_run_that_takes_too_long_fails(
    ctx: dict[str, Any], db: AsyncSession, run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def never(_seconds: float) -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr("app.ai.graph.asyncio", SimpleNamespace(sleep=never))
    monkeypatch.setattr(tasks, "RUN_TIMEOUT_SECONDS", 0.3)
    with pytest.raises(TimeoutError):
        await execute_run(ctx, str(run.id))
    await db.refresh(run)
    assert run.status == RunStatus.FAILED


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
    await execute_to_the_end(ctx, db, run)
    before = await _events(db, run)
    await execute_run(ctx, str(run.id))
    assert await _events(db, run) == before


async def test_stopping_after_the_last_step_still_completes_the_run(
    ctx: dict[str, Any], db: AsyncSession, run: Run
) -> None:
    await execute_run(ctx, str(run.id))
    await answer(db, run)
    # Every step is checkpointed, but the worker stopped before updating the run.
    await ctx["graph"].ainvoke(Command(resume=run.answers), run_config(run.id))

    await execute_run(ctx, str(run.id))
    await db.refresh(run)
    assert run.status == RunStatus.COMPLETED
    assert run.result == RESULT


async def test_stopping_before_the_question_is_shown_asks_it_again(
    ctx: dict[str, Any], db: AsyncSession, run: Run
) -> None:
    # The question is checkpointed, but the worker stopped before updating the run.
    await ctx["graph"].ainvoke({"steps_done": []}, run_config(run.id))

    await execute_to_the_end(ctx, db, run)
    assert run.result == RESULT
