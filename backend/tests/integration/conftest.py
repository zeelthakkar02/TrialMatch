"""Integration tests use a real Postgres, in a throwaway database rebuilt on every test run."""

import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from arq import ArqRedis
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from redis import Redis
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.ai.graph import STEPS, build_graph
from app.core.config import Settings
from app.db.models import Run, RunStatus, User
from app.main import create_app
from app.workers.settings import checkpoint_pool
from app.workers.tasks import execute_run

TEST_DATABASE = "trialmatch_test"
TEST_REDIS_URL = "redis://127.0.0.1:6389/15"  # database 15, separate from the app's 0
ANSWERS = {"heart_failure": "No"}
RESULT = {"steps_done": list(STEPS), "answers": ANSWERS}


async def _recreate_test_database(admin_url: str) -> None:
    engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    async with engine.connect() as connection:
        await connection.execute(text(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)"))
        await connection.execute(text(f"CREATE DATABASE {TEST_DATABASE}"))
    await engine.dispose()


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    admin_url = os.environ.get("TEST_ADMIN_DATABASE_URL")
    if not admin_url:
        pytest.fail("Run integration tests with `make test` (and `make up` first).")
    asyncio.run(_recreate_test_database(admin_url))

    test_url = make_url(admin_url).set(database=TEST_DATABASE)
    config = Config(Path(__file__).parents[2] / "alembic.ini")
    config.attributes["database_url"] = test_url.render_as_string(hide_password=False)
    command.upgrade(config, "head")
    return config


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def db(alembic_config: Config) -> AsyncIterator[AsyncSession]:
    """A database session. All users, and everything they own, are deleted after each test."""
    engine = create_async_engine(alembic_config.attributes["database_url"], poolclass=NullPool)
    async with AsyncSession(engine, expire_on_commit=False) as session:
        yield session
    await engine.dispose()
    await _delete_all_users(alembic_config.attributes["database_url"])


async def _delete_all_users(database_url: str) -> None:
    engine = create_async_engine(database_url, poolclass=NullPool)
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE users CASCADE"))
    await engine.dispose()


@pytest.fixture
def app(alembic_config: Config) -> Iterator[FastAPI]:
    """The real app, using the test database and an empty test Redis."""
    database_url = alembic_config.attributes["database_url"]
    with Redis.from_url(TEST_REDIS_URL) as redis:
        redis.flushdb()
    yield create_app(Settings(database_url=database_url, redis_url=TEST_REDIS_URL))
    asyncio.run(_delete_all_users(database_url))


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


def register(client: TestClient, email: str) -> None:
    body = {"email": email, "password": "correct horse battery"}
    assert client.post("/api/v1/auth/register", json=body).status_code == 201


def start_run(client: TestClient, key: str) -> str:
    response = client.post("/api/v1/runs", headers={"Idempotency-Key": key})
    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    run_id: str = response.json()["id"]
    return run_id


@pytest.fixture
async def ctx(alembic_config: Config, db: AsyncSession) -> AsyncIterator[dict[str, Any]]:
    """What the worker gives each job, with instant steps and real saved checkpoints."""
    async with checkpoint_pool(alembic_config.attributes["database_url"]) as pool:
        checkpointer = AsyncPostgresSaver(pool)
        await checkpointer.setup()
        async with ArqRedis.from_url(TEST_REDIS_URL) as redis:
            await redis.flushdb()
            graph = build_graph(checkpointer, step_seconds=0)
            yield {"engine": db.bind, "redis": redis, "graph": graph}


async def answer(db: AsyncSession, run: Run) -> None:
    """What the API saves when the user answers."""
    await db.refresh(run)
    run.status, run.answers = RunStatus.QUEUED, ANSWERS
    await db.commit()


async def execute_to_the_end(ctx: dict[str, Any], db: AsyncSession, run: Run) -> None:
    await execute_run(ctx, str(run.id))
    await db.refresh(run)
    assert run.status == RunStatus.AWAITING_INPUT
    await answer(db, run)
    await execute_run(ctx, str(run.id))
    await db.refresh(run)


@pytest.fixture
async def run(db: AsyncSession) -> Run:
    user = User(email="maria@example.com", password_hash="hash")
    db.add(user)
    await db.flush()
    run = Run(user_id=user.id, idempotency_key="click-1")
    db.add(run)
    await db.commit()
    return run
