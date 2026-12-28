import asyncio
import json
from typing import Any
from uuid import UUID

import pytest
from arq import ArqRedis
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Run, RunStatus
from app.services.event_service import record_event, sse_stream
from tests.integration.conftest import execute_to_the_end, register, start_run

pytestmark = pytest.mark.anyio


def _seqs(text: str) -> list[int]:
    return [json.loads(line[6:])["seq"] for line in text.splitlines() if line.startswith("data: {")]


async def test_a_waiting_browser_gets_events_as_they_happen(
    ctx: dict[str, Any],
    db: AsyncSession,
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
        await execute_to_the_end(ctx, db, run)
        await listening  # the stream ends by itself when the run does
    assert _seqs("".join(received)) == list(range(1, 14))


async def test_reconnecting_sends_only_what_was_missed(
    client: TestClient,
    db: AsyncSession,
    ctx: dict[str, Any],
) -> None:
    register(client, "maria@example.com")
    run_id = start_run(client, "click-1")
    run = await db.get_one(Run, UUID(run_id))
    await execute_to_the_end(ctx, db, run)
    url = f"/api/v1/runs/{run_id}/events"

    everything = client.get(url)
    assert everything.headers["content-type"].startswith("text/event-stream")
    assert _seqs(everything.text) == list(range(1, 14))
    assert _seqs(client.get(url, headers={"Last-Event-ID": "10"}).text) == [11, 12, 13]
    assert client.get(url, headers={"Last-Event-ID": "13"}).status_code == 204

    register(client, "john@example.com")  # this browser is now John
    assert client.get(url).status_code == 404


async def test_an_event_is_kept_when_redis_is_down(
    db: AsyncSession,
    run: Run,
) -> None:
    async with ArqRedis.from_url("redis://127.0.0.1:1/0") as no_redis:
        await record_event(db, no_redis, run.id, "started", {}, status=RunStatus.RUNNING)
    assert await db.scalar(select(Run.last_event_seq).where(Run.id == run.id)) == 1
