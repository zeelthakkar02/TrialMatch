"""Login rules. Knows about users and sessions, but nothing about HTTP or cookies."""

from datetime import UTC, datetime, timedelta
from http import HTTPStatus

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import hash_password, hash_token, new_session_token, verify_password
from app.db.models import User, UserSession

SESSION_LIFETIME = timedelta(days=7)


async def register(db: AsyncSession, email: str, password: str) -> tuple[User, str]:
    """Create an account and log it in. Returns the user and their session token."""
    password_hash = await hash_password(password)
    # The database decides whether the email is free, so two simultaneous sign-ups can't both win.
    user = await db.scalar(
        insert(User)
        .values(email=email, password_hash=password_hash)
        .on_conflict_do_nothing(index_elements=[User.email])
        .returning(User)
    )
    if user is None:
        raise AppError(
            "CONFLICT", HTTPStatus.CONFLICT, "An account with this email already exists."
        )
    token = _start_session(db, user)
    await db.commit()
    return user, token


async def login(db: AsyncSession, email: str, password: str) -> tuple[User, str]:
    user = await db.scalar(select(User).where(User.email == email))
    password_ok = await verify_password(password, user.password_hash if user else None)
    if user is None or not password_ok:
        # Same answer for both, so nobody can use login to find out who has an account.
        raise AppError(
            "INVALID_CREDENTIALS", HTTPStatus.UNAUTHORIZED, "That email or password isn't right."
        )
    await db.execute(
        delete(UserSession).where(
            UserSession.user_id == user.id, UserSession.expires_at <= datetime.now(UTC)
        )
    )
    token = _start_session(db, user)
    await db.commit()
    return user, token


async def logout(db: AsyncSession, token: str) -> None:
    await db.execute(delete(UserSession).where(UserSession.token_hash == hash_token(token)))
    await db.commit()


async def get_user_by_token(db: AsyncSession, token: str) -> User | None:
    user: User | None = await db.scalar(
        select(User)
        .join(UserSession)
        .where(
            UserSession.token_hash == hash_token(token),
            UserSession.expires_at > datetime.now(UTC),
        )
    )
    return user


def _start_session(db: AsyncSession, user: User) -> str:
    token = new_session_token()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=datetime.now(UTC) + SESSION_LIFETIME,
        )
    )
    return token
