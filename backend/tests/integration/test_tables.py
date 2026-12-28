from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User, UserSession


def test_migrations_match_models_and_can_be_undone(alembic_config: Config) -> None:
    command.check(alembic_config)  # fails if a model changed without a migration
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")


@pytest.mark.anyio
async def test_same_email_twice_is_rejected(db: AsyncSession) -> None:
    db.add(User(email="maria@example.com", password_hash="hash-1"))
    await db.flush()
    db.add(User(email="maria@example.com", password_hash="hash-2"))
    with pytest.raises(IntegrityError, match="uq_users_email"):
        await db.flush()


@pytest.mark.anyio
async def test_uppercase_email_is_rejected(db: AsyncSession) -> None:
    db.add(User(email="Maria@example.com", password_hash="hash"))
    with pytest.raises(IntegrityError, match="ck_users_email_lowercase"):
        await db.flush()


@pytest.mark.anyio
async def test_deleting_a_user_deletes_their_sessions(db: AsyncSession) -> None:
    user = User(email="maria@example.com", password_hash="hash")
    db.add(user)
    await db.flush()
    expires_at = datetime.now(UTC) + timedelta(days=7)
    db.add(UserSession(user_id=user.id, token_hash=b"x" * 32, expires_at=expires_at))
    await db.flush()

    await db.execute(delete(User).where(User.id == user.id))

    assert await db.scalar(select(func.count()).select_from(UserSession)) == 0
