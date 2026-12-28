"""Creating runs and reading them."""

from collections.abc import Sequence
from http import HTTPStatus
from uuid import UUID

from arq import ArqRedis
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import Run, RunStatus


async def start_run(db: AsyncSession, queue: ArqRedis, user_id: UUID, idempotency_key: str) -> Run:
    """Save a run and queue it. Repeating the same key returns the same run."""
    await db.execute(
        insert(Run)
        .values(user_id=user_id, idempotency_key=idempotency_key)
        .on_conflict_do_nothing(constraint="uq_runs_user_id_idempotency_key")
    )
    await db.commit()  # before queueing, or the worker could look for a run that isn't there yet

    run = await db.scalar(
        select(Run).where(Run.user_id == user_id, Run.idempotency_key == idempotency_key)
    )
    assert run is not None  # noqa: S101  (inserted just above, or it already existed)
    if run.status == RunStatus.QUEUED:
        # Safe to repeat: the queue ignores a job ID it already has. So if Redis was down
        # the first time, trying again with the same key repairs the run.
        await queue.enqueue_job("execute_run", str(run.id), _job_id=str(run.id))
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
