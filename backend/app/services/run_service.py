"""Creating runs, reading them, and what a user can do to them."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from uuid import UUID

from arq import ArqRedis
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import FINISHED, Run, RunStatus, User
from app.services.event_service import record_event

MAX_ACTIVE_RUNS = 2
HEARTBEAT_TIMEOUT = timedelta(seconds=60)

# Runs that need a worker: new ones, and ones whose worker stopped giving signs of life.
NEEDS_WORKER = or_(
    Run.status == RunStatus.QUEUED,
    and_(
        Run.status == RunStatus.RUNNING,
        or_(Run.heartbeat_at.is_(None), Run.heartbeat_at < func.now() - HEARTBEAT_TIMEOUT),
    ),
)


async def enqueue(queue: ArqRedis, run: Run) -> None:
    """Ask for a worker. Safe to repeat: a worker only starts runs that need one.

    The queue ignores a job ID it already has, so repeats don't pile up. The number changes with
    every event, because the queue keeps the ID of a killed worker's job locked for a long time.
    """
    await queue.enqueue_job("execute_run", str(run.id), _job_id=f"{run.id}:{run.last_event_seq}")


async def start_run(db: AsyncSession, queue: ArqRedis, user_id: UUID, idempotency_key: str) -> Run:
    """Save a run and queue it. Repeating the same key returns the same run."""
    await _lock_user(db, user_id)
    run = await db.scalar(
        select(Run).where(Run.user_id == user_id, Run.idempotency_key == idempotency_key)
    )
    if run is None:
        await _check_active_runs(db, user_id)
        run = Run(user_id=user_id, idempotency_key=idempotency_key)
        db.add(run)
    await db.commit()  # before queueing, or the worker could look for a run that isn't there yet

    if run.status == RunStatus.QUEUED:
        await enqueue(queue, run)
    return run


async def resume_run(
    db: AsyncSession, queue: ArqRedis, user_id: UUID, run_id: UUID, answers: dict[str, str]
) -> Run:
    """Save the answers and queue the run again."""
    await _lock_user(db, user_id)
    run = await get_run(db, user_id, run_id)
    not_waiting = AppError("CONFLICT", HTTPStatus.CONFLICT, "This run isn't waiting for an answer.")
    if run.status != RunStatus.AWAITING_INPUT:
        raise not_waiting
    options = {question["id"]: question["options"] for question in run.questions or []}
    if answers.keys() != options.keys() or any(
        answer not in options[question] for question, answer in answers.items()
    ):
        raise AppError(
            "VALIDATION_ERROR",
            HTTPStatus.UNPROCESSABLE_ENTITY,
            "Please choose one of the answers for every question.",
        )
    await _check_active_runs(db, user_id)

    saved = await record_event(
        db,
        queue,
        run_id,
        "answered",
        {"answers": answers},
        Run.status == RunStatus.AWAITING_INPUT,  # it may have been cancelled just now
        status=RunStatus.QUEUED,
        answers=answers,
    )
    if not saved:
        raise not_waiting
    await db.refresh(run)
    await enqueue(queue, run)
    return run


async def cancel_run(db: AsyncSession, queue: ArqRedis, user_id: UUID, run_id: UUID) -> Run:
    """Stop a run. Its worker notices that it lost the run, and stops too."""
    run = await get_run(db, user_id, run_id)
    await record_event(
        db,
        queue,
        run_id,
        "cancelled",
        {},
        Run.status.not_in(FINISHED),
        status=RunStatus.CANCELLED,
        lease_id=None,
        current_step=None,
        completed_at=datetime.now(UTC),
    )
    await db.refresh(run)
    if run.status != RunStatus.CANCELLED:  # cancelling twice is fine
        raise AppError("CONFLICT", HTTPStatus.CONFLICT, "This run has already finished.")
    return run


async def list_runs(db: AsyncSession, user_id: UUID) -> Sequence[Run]:
    runs = await db.scalars(
        select(Run).where(Run.user_id == user_id).order_by(Run.created_at.desc()).limit(50)
    )
    return runs.all()


async def get_run(db: AsyncSession, user_id: UUID, run_id: UUID) -> Run:
    run = await db.scalar(select(Run).where(Run.id == run_id, Run.user_id == user_id))
    if run is None:
        # Same answer for "doesn't exist" and "belongs to someone else".
        raise AppError("NOT_FOUND", HTTPStatus.NOT_FOUND, "We couldn't find that run.")
    return run


async def _lock_user(db: AsyncSession, user_id: UUID) -> None:
    """Make this user's requests take turns until the next commit.

    Otherwise two requests could both count one active run, and both start another.
    """
    await db.execute(select(User.id).where(User.id == user_id).with_for_update(key_share=True))


async def _check_active_runs(db: AsyncSession, user_id: UUID) -> None:
    # Paused runs don't count: they keep no worker busy, and could wait for days.
    active = await db.scalar(
        select(func.count())
        .select_from(Run)
        .where(Run.user_id == user_id, Run.status.in_((RunStatus.QUEUED, RunStatus.RUNNING)))
    )
    if active is not None and active >= MAX_ACTIVE_RUNS:
        raise AppError(
            "TOO_MANY_RUNS",
            HTTPStatus.TOO_MANY_REQUESTS,
            f"You already have {MAX_ACTIVE_RUNS} runs in progress. "
            "Wait for one to finish, or cancel one.",
        )
