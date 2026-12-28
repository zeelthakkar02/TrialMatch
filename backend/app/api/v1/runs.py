"""Start a run and look at runs. The work itself happens in the worker."""

from collections.abc import Sequence
from http import HTTPStatus
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import StreamingResponse

from app.core.deps import CurrentUser, Db
from app.core.rate_limit import rate_limit
from app.db.models import FINISHED, Run
from app.schemas.run import ResumeRequest, RunResponse
from app.services import event_service, run_service

router = APIRouter(prefix="/runs", tags=["runs"])

IdempotencyKey = Annotated[
    str, Header(min_length=1, max_length=100, description="A new random value for each click.")
]


@router.post(
    "",
    status_code=HTTPStatus.ACCEPTED,  # 202: "got it, not finished yet"
    response_model=RunResponse,
    dependencies=[Depends(rate_limit("start_run", max_requests=5, window_seconds=60))],
)
async def start_run(
    request: Request, user: CurrentUser, db: Db, idempotency_key: IdempotencyKey
) -> Run:
    return await run_service.start_run(db, request.app.state.redis, user.id, idempotency_key)


@router.get("", response_model=list[RunResponse])
async def list_runs(user: CurrentUser, db: Db) -> Sequence[Run]:
    return await run_service.list_runs(db, user.id)


@router.get("/{run_id}", response_model=RunResponse)
async def get_run(run_id: UUID, user: CurrentUser, db: Db) -> Run:
    return await run_service.get_run(db, user.id, run_id)


@router.post("/{run_id}/resume", status_code=HTTPStatus.ACCEPTED, response_model=RunResponse)
async def resume_run(
    run_id: UUID, body: ResumeRequest, request: Request, user: CurrentUser, db: Db
) -> Run:
    """Answer the questions of a paused run, so it can continue."""
    return await run_service.resume_run(db, request.app.state.redis, user.id, run_id, body.answers)


@router.post("/{run_id}/cancel", status_code=HTTPStatus.ACCEPTED, response_model=RunResponse)
async def cancel_run(run_id: UUID, request: Request, user: CurrentUser, db: Db) -> Run:
    return await run_service.cancel_run(db, request.app.state.redis, user.id, run_id)


@router.get("/{run_id}/events", response_class=StreamingResponse)
async def stream_events(
    run_id: UUID,
    request: Request,
    user: CurrentUser,
    db: Db,
    last_event_id: Annotated[int, Header(ge=0)] = 0,
) -> Any:
    """Live progress (Server-Sent Events). Sends events after Last-Event-ID, then new ones."""
    run = await run_service.get_run(db, user.id, run_id)
    if run.status in FINISHED and run.last_event_seq <= last_event_id:
        return Response(status_code=HTTPStatus.NO_CONTENT)  # tells the browser to stop reconnecting

    # Give the database connection back now. This response may stay open for minutes.
    await db.close()
    state = request.app.state
    return StreamingResponse(
        event_service.sse_stream(state.engine, state.redis, run_id, last_event_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},  # no proxy buffering
    )
