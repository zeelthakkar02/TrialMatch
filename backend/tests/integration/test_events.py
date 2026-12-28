import asyncio
import json
from typing import Any

import pytest
from arq import ArqRedis
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Run, RunStatus
from app.services.event_service import record_event, sse_stream
from app.workers.tasks import execute_run
from tests.integration.conftest import register, start_run

pytestmark = pytest.mark.anyio


def _seqs(text: str) -> list[int]:
    return [json.loads(line[6:])["seq"] for line in text.splitlines() if line.startswith("data: {")]


async def test_a_waiting_browser_gets_events_as_they_happen(
    ctx: dict[str, Any],
    run: Run,
) -> None:
    received: list[str] = []

    async def browser() -> None:
        async for chunk in sse_stream(ctx["engine"], ctx["redis"], run.id, 0):
            received.append(chunk)

    async with asyncio.timeout(4):  # less than the 5 s ping, so Redis must wake it up
        listening = asyncio.create_task(browser())
        await asyncio.sleep(0.2)
        assert _seqs("".join(received)) == []  # nothing has happened yet
        await execute_run(ctx, str(run.id))
        await listening  # the stream ends by itself when the run does
    assert _seqs("".join(received)) == [1, 2, 3, 4, 5, 6, 7, 8]


async def test_reconnecting_sends_only_what_was_missed(
    client: TestClient,
    db: AsyncSession,
    ctx: dict[str, Any],
) -> None:
    register(client, "maria@example.com")
    run_id = start_run(client, "click-1")
    await execute_run(ctx, run_id)
    url = f"/api/v1/runs/{run_id}/events"

    everything = client.get(url)
    assert everything.headers["content-type"].startswith("text/event-stream")
    assert _seqs(everything.text) == [1, 2, 3, 4, 5, 6, 7, 8]
    assert _seqs(client.get(url, headers={"Last-Event-ID": "5"}).text) == [6, 7, 8]
    assert client.get(url, headers={"Last-Event-ID": "8"}).status_code == 204

    register(client, "john@example.com")  # this browser is now John
    assert client.get(url).status_code == 404


async def test_an_event_is_kept_when_redis_is_down(
    db: AsyncSession,
    run: Run,
) -> None:
    async with ArqRedis.from_url("redis://127.0.0.1:1/0") as no_redis:
        await record_event(db, no_redis, run.id, "started", {}, status=RunStatus.RUNNING)
    assert await db.scalar(select(Run.last_event_seq).where(Run.id == run.id)) == 1
