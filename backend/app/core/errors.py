"""One error format for the whole API: {"error": {"code", "message", "request_id"}}."""

from http import HTTPStatus

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

log = structlog.get_logger()

# Framework errors (such as an unknown URL) mapped to our codes and friendly messages.
HTTP_ERRORS = {
    401: ("UNAUTHORIZED", "Please log in to continue."),
    403: ("FORBIDDEN", "You don't have access to that."),
    404: ("NOT_FOUND", "We couldn't find that."),
    405: ("METHOD_NOT_ALLOWED", "That action isn't supported here."),
}


class AppError(Exception):
    """An expected failure. `message` is shown to the user, so keep internals out of it."""

    def __init__(
        self,
        code: str,
        status: HTTPStatus,
        message: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.status = status
        self.message = message
        self.headers = headers


def error_response(
    request: Request, status: int, code: str, message: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    request_id = request.state.request_id
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message, "request_id": request_id}},
        headers={**(headers or {}), "X-Request-ID": request_id},
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return error_response(request, exc.status, exc.code, exc.message, exc.headers)

    @app.exception_handler(HTTPException)
    async def handle_http_error(request: Request, exc: HTTPException) -> JSONResponse:
        code, message = HTTP_ERRORS.get(
            exc.status_code, ("REQUEST_FAILED", "We couldn't complete that request.")
        )
        headers = dict(exc.headers) if exc.headers else None
        return error_response(request, exc.status_code, code, message, headers)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Log which fields failed, never their values: they may be passwords or patient text.
        log.info("validation_failed", fields=[".".join(map(str, e["loc"])) for e in exc.errors()])
        return error_response(
            request,
            422,
            "VALIDATION_ERROR",
            "Some of the information isn't valid. Please check it.",
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        # Starlette re-raises after this response, so the server log gets the stack trace.
        # The user only gets the request_id to quote to support.
        log.error("unhandled_error", error_type=type(exc).__name__)
        return error_response(
            request, 500, "INTERNAL_ERROR", "Something went wrong on our side. Please try again."
        )
