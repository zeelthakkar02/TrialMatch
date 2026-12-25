"""Start a run and look at runs. The work itself happens in the worker."""

from collections.abc import Sequence
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request

from app.core.deps import CurrentUser, Db
from app.core.rate_limit import rate_limit
from app.db.models import Run
from app.schemas.run import RunResponse
from app.services import run_service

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
