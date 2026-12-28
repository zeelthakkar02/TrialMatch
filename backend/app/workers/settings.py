"""How the worker starts: `arq app.workers.settings.WorkerSettings`."""

from typing import Any

from arq import cron
from arq.connections import RedisSettings
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.ai.graph import build_graph
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.workers.tasks import RUN_TIMEOUT_SECONDS, execute_run, recover_runs


def checkpoint_pool(database_url: str) -> AsyncConnectionPool[Any]:
    """LangGraph's checkpointer uses the psycopg driver, with these required options."""
    url = make_url(database_url).set(drivername="postgresql")
    return AsyncConnectionPool(
        url.render_as_string(hide_password=False),
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        open=False,
    )


async def startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    ctx["engine"] = create_async_engine(str(settings.database_url), pool_pre_ping=True)
    ctx["pool"] = checkpoint_pool(str(settings.database_url))
    await ctx["pool"].open(wait=True)
    checkpointer = AsyncPostgresSaver(ctx["pool"])
    await checkpointer.setup()  # creates LangGraph's own tables the first time
    ctx["graph"] = build_graph(checkpointer)


async def shutdown(ctx: dict[str, Any]) -> None:
    await ctx["pool"].close()
    await ctx["engine"].dispose()


class WorkerSettings:
    functions = [execute_run]
    cron_jobs = [cron(recover_runs, second={0, 15, 30, 45})]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(str(get_settings().redis_url))
    max_jobs = 5
    job_timeout = RUN_TIMEOUT_SECONDS + 60  # our own timeout fires first and marks the run failed
    keep_result = 0  # results live in Postgres
    health_check_interval = 15
