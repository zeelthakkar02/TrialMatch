"""Limits how often one address can call an endpoint, counted in Redis."""

from collections.abc import Awaitable, Callable
from http import HTTPStatus

from fastapi import Request

from app.core.errors import AppError


def rate_limit(name: str, max_requests: int, window_seconds: int) -> Callable[..., Awaitable[None]]:
    async def check(request: Request) -> None:
        client = request.client.host if request.client else "unknown"
        key = f"rate:{name}:{client}"
        # The counter is created with an expiry, so it resets itself when the window ends.
        async with request.app.state.redis.pipeline(transaction=True) as pipe:
            pipe.set(key, 0, ex=window_seconds, nx=True)
            pipe.incr(key)
            pipe.ttl(key)
            _, count, seconds_left = await pipe.execute()
        if count > max_requests:
            raise AppError(
                "RATE_LIMITED",
                HTTPStatus.TOO_MANY_REQUESTS,
                "Too many attempts. Please wait a minute and try again.",
                headers={"Retry-After": str(max(seconds_left, 1))},
            )

    return check
