"""Tells Alembic which database to change and which models to compare it with."""

import asyncio
import os

from alembic import context
from sqlalchemy import Connection, pool
from sqlalchemy.ext.asyncio import create_async_engine

import app.db.models  # noqa: F401  (registers the tables on Base)
from app.db.base import Base


def is_ours(name: str | None, type_: str, _parents: object) -> bool:
    # LangGraph creates and updates its checkpoint tables itself, so leave those alone.
    return not (type_ == "table" and name is not None and name.startswith("checkpoint"))


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, include_name=is_ours)
    with context.begin_transaction():
        context.run_migrations()


async def main() -> None:
    # Tests pass their own database URL; everything else uses the environment variable.
    url = context.config.attributes.get("database_url") or os.environ["DATABASE_URL"]
    engine = create_async_engine(url, poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(run_migrations)
    await engine.dispose()


asyncio.run(main())
