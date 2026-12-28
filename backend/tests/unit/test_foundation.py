from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def app() -> FastAPI:
    app = create_app()

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret database password")

    @app.get("/number")
    async def number(value: int) -> int:
        return value

    return app


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def test_live(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.headers["X-Request-ID"]


@pytest.mark.parametrize(
    ("path", "status", "code"),
    [
        ("/nope", 404, "NOT_FOUND"),
        ("/number?value=abc", 422, "VALIDATION_ERROR"),
        ("/boom", 500, "INTERNAL_ERROR"),
        ("/api/v1/health/ready", 503, "NOT_READY"),  # database and Redis are unreachable here
    ],
)
def test_errors_share_one_format(client: TestClient, path: str, status: int, code: str) -> None:
    response = client.get(path)
    error = response.json()["error"]
    assert response.status_code == status
    assert error["code"] == code
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_unexpected_error_hides_details(client: TestClient) -> None:
    body = client.get("/boom").text
    assert "secret" not in body
    assert "RuntimeError" not in body
