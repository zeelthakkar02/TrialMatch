"""Things routes can ask for: a database session, the logged-in user, a safe origin."""

from collections.abc import AsyncIterator
from http import HTTPStatus
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import User
from app.services import auth_service

SESSION_COOKIE = "trialmatch_session"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    async with AsyncSession(request.app.state.engine, expire_on_commit=False) as db:
        yield db


Db = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(request: Request, db: Db) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    user = await auth_service.get_user_by_token(db, token) if token else None
    if user is None:
        raise AppError("UNAUTHORIZED", HTTPStatus.UNAUTHORIZED, "Please log in to continue.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def check_origin(request: Request) -> None:
    """CSRF protection: other websites may not change things using our user's cookie.

    Browsers add the Origin header to these requests, and a website cannot fake it.
    """
    origin = request.headers.get("origin")
    if request.method in SAFE_METHODS or origin is None:
        return
    own_origin = f"{request.url.scheme}://{request.url.netloc}"
    if origin not in (request.app.state.settings.frontend_origin, own_origin):
        raise AppError("FORBIDDEN", HTTPStatus.FORBIDDEN, "This request isn't allowed.")
