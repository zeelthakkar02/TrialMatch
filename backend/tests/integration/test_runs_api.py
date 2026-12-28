from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from redis import Redis

from tests.integration.conftest import TEST_REDIS_URL, register, start_run


@pytest.fixture
def maria(client: TestClient) -> TestClient:
    """A client logged in as Maria."""
    register(client, "maria@example.com")
    return client


def test_starting_a_run_saves_and_queues_it(maria: TestClient) -> None:
    run_id = start_run(maria, "click-1")

    assert maria.get(f"/api/v1/runs/{run_id}").json()["status"] == "queued"
    with Redis.from_url(TEST_REDIS_URL) as redis:
        assert redis.zrange("arq:queue", 0, -1) == [run_id.encode()]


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
