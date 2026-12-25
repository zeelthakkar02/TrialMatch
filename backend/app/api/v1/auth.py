"""Register, log in, log out, and "who am I?"."""

from http import HTTPStatus

from fastapi import APIRouter, Depends, Request, Response

from app.core.deps import SESSION_COOKIE, CurrentUser, Db
from app.core.rate_limit import rate_limit
from app.db.models import User
from app.schemas.auth import LoginRequest, RegisterRequest, UserResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])
limit_attempts = Depends(rate_limit("auth", max_requests=10, window_seconds=60))


def _set_session_cookie(request: Request, response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(auth_service.SESSION_LIFETIME.total_seconds()),
        httponly=True,  # JavaScript can't read it, so injected scripts can't steal it
        secure=request.app.state.settings.environment != "local",  # HTTPS only once deployed
        samesite="lax",  # not sent with POSTs from other websites
    )


@router.post(
    "/register",
    status_code=HTTPStatus.CREATED,
    response_model=UserResponse,
    dependencies=[limit_attempts],
)
async def register(body: RegisterRequest, request: Request, response: Response, db: Db) -> User:
    user, token = await auth_service.register(db, body.email, body.password.get_secret_value())
    _set_session_cookie(request, response, token)
    return user


@router.post("/login", response_model=UserResponse, dependencies=[limit_attempts])
async def login(body: LoginRequest, request: Request, response: Response, db: Db) -> User:
    user, token = await auth_service.login(db, body.email, body.password.get_secret_value())
    _set_session_cookie(request, response, token)
    return user


@router.post("/logout", status_code=HTTPStatus.NO_CONTENT)
async def logout(request: Request, response: Response, db: Db) -> None:
    if token := request.cookies.get(SESSION_COOKIE):
        await auth_service.logout(db, token)
    response.delete_cookie(SESSION_COOKIE)


@router.get("/me", response_model=UserResponse)
async def me(user: CurrentUser) -> User:
    return user
