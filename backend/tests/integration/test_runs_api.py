import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import update
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.ai.graph import QUESTIONS
from app.db.models import Run, RunStatus
from tests.integration.conftest import ANSWERS, TEST_REDIS_URL, register, start_run


@pytest.fixture
def maria(client: TestClient) -> TestClient:
    """A client logged in as Maria."""
    register(client, "maria@example.com")
    return client


def test_starting_a_run_saves_and_queues_it(maria: TestClient) -> None:
    run_id = start_run(maria, "click-1")

    assert maria.get(f"/api/v1/runs/{run_id}").json()["status"] == "queued"
    with Redis.from_url(TEST_REDIS_URL) as redis:
        assert redis.zrange("arq:queue", 0, -1) == [f"{run_id}:0".encode()]


def test_the_same_click_twice_makes_one_run(maria: TestClient) -> None:
    first, repeat, second = start_run(maria, "a"), start_run(maria, "a"), start_run(maria, "b")

    assert first == repeat != second
    assert [run["id"] for run in maria.get("/api/v1/runs").json()] == [second, first]
    with Redis.from_url(TEST_REDIS_URL) as redis:
        assert redis.zcard("arq:queue") == 2


def test_other_users_cannot_see_your_run(maria: TestClient) -> None:
    run_id = start_run(maria, "same-key")
    register(maria, "john@example.com")  # this browser is now John

    theirs = maria.get(f"/api/v1/runs/{run_id}")
    missing = maria.get(f"/api/v1/runs/{uuid4()}")
    assert theirs.status_code == missing.status_code == 404
    assert theirs.json()["error"]["message"] == missing.json()["error"]["message"]
    assert maria.get("/api/v1/runs").json() == []
    assert start_run(maria, "same-key") != run_id  # keys belong to one user


def test_runs_need_a_login_and_a_key(client: TestClient) -> None:
    assert client.get("/api/v1/runs").status_code == 401
    assert client.post("/api/v1/runs", headers={"Idempotency-Key": "a"}).status_code == 401
    register(client, "maria@example.com")
    assert client.post("/api/v1/runs").status_code == 422


def _set(run_id: str, app: FastAPI, **values: Any) -> None:
    """Change a run directly, instead of waiting for a worker to do it."""

    async def change() -> None:
        engine = create_async_engine(str(app.state.settings.database_url), poolclass=NullPool)
        async with engine.begin() as connection:
            await connection.execute(update(Run).where(Run.id == UUID(run_id)).values(**values))
        await engine.dispose()

    asyncio.run(change())


def test_only_two_runs_at_a_time(maria: TestClient, app: FastAPI) -> None:
    first, _ = start_run(maria, "a"), start_run(maria, "b")

    refused = maria.post("/api/v1/runs", headers={"Idempotency-Key": "c"})
    assert (refused.status_code, refused.json()["error"]["code"]) == (429, "TOO_MANY_RUNS")
    assert start_run(maria, "a") == first  # repeating a click still works

    _set(first, app, status=RunStatus.AWAITING_INPUT)  # paused runs don't count
    start_run(maria, "c")


def test_simultaneous_starts_cannot_get_past_the_limit(maria: TestClient) -> None:
    def start(key: str) -> int:
        return maria.post("/api/v1/runs", headers={"Idempotency-Key": key}).status_code

    with ThreadPoolExecutor() as threads:
        assert sorted(threads.map(start, "abcde")) == [202, 202, 429, 429, 429]


def test_answering_queues_the_run_again(maria: TestClient, app: FastAPI) -> None:
    run_id = start_run(maria, "a")
    url = f"/api/v1/runs/{run_id}/resume"
    good = {"answers": ANSWERS}
    assert maria.post(url, json=good).status_code == 409  # not waiting yet
    _set(run_id, app, status=RunStatus.AWAITING_INPUT, questions=QUESTIONS, last_event_seq=7)
    assert maria.get(f"/api/v1/runs/{run_id}").json()["questions"] == QUESTIONS

    for wrong in ({}, {"heart_failure": "Maybe"}, {"age": "No"}, {**ANSWERS, "age": "No"}):
        assert maria.post(url, json={"answers": wrong}).status_code == 422

    answered = maria.post(url, json=good)
    assert (answered.status_code, answered.json()["status"]) == (202, "queued")
    with Redis.from_url(TEST_REDIS_URL) as redis:
        assert f"{run_id}:8".encode() in redis.zrange("arq:queue", 0, -1)
    assert maria.post(url, json=good).status_code == 409  # already answered


def test_a_run_can_be_cancelled_until_it_finishes(maria: TestClient, app: FastAPI) -> None:
    run_id = start_run(maria, "a")
    for _ in range(2):  # clicking twice is fine
        response = maria.post(f"/api/v1/runs/{run_id}/cancel")
        assert (response.status_code, response.json()["status"]) == (202, "cancelled")
    # Exactly one event, and it ends the stream.
    assert maria.get(f"/api/v1/runs/{run_id}/events").text.count('"cancelled"') == 1

    _set(run_id, app, status=RunStatus.COMPLETED)
    assert maria.post(f"/api/v1/runs/{run_id}/cancel").status_code == 409


def test_other_users_cannot_change_your_run(maria: TestClient) -> None:
    run_id = start_run(maria, "a")
    register(maria, "john@example.com")  # this browser is now John
    assert maria.post(f"/api/v1/runs/{run_id}/cancel").status_code == 404
    resume = maria.post(f"/api/v1/runs/{run_id}/resume", json={"answers": ANSWERS})
    assert resume.status_code == 404
