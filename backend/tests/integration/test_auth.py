from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import SESSION_COOKIE
from app.db.models import User, UserSession

MARIA = {"email": "maria@example.com", "password": "correct horse battery"}


def register(client: TestClient) -> None:
    assert client.post("/api/v1/auth/register", json=MARIA).status_code == 201


def test_register_logs_you_in(client: TestClient) -> None:
    response = client.post("/api/v1/auth/register", json=MARIA)

    assert response.status_code == 201
    assert response.json().keys() == {"id", "email", "created_at"}  # no password hash
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert client.get("/api/v1/auth/me").json()["email"] == MARIA["email"]


def test_cookie_is_https_only_in_production(app: FastAPI) -> None:
    app.state.settings.environment = "production"
    with TestClient(app) as client:
        response = client.post("/api/v1/auth/register", json=MARIA)
    assert "Secure" in response.headers["set-cookie"]


def test_email_ignores_capital_letters(client: TestClient) -> None:
    register(client)
    shouting = {**MARIA, "email": "MARIA@Example.com"}
    assert client.post("/api/v1/auth/login", json=shouting).status_code == 200
    response = client.post("/api/v1/auth/register", json=shouting)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


def test_wrong_password_and_unknown_email_look_the_same(client: TestClient) -> None:
    register(client)
    client.cookies.clear()
    wrong_password = client.post("/api/v1/auth/login", json={**MARIA, "password": "wrong"})
    unknown_email = client.post("/api/v1/auth/login", json={**MARIA, "email": "no@example.com"})

    for response in (wrong_password, unknown_email):
        assert response.status_code == 401
        assert "set-cookie" not in response.headers
    first, second = wrong_password.json()["error"], unknown_email.json()["error"]
    assert (first["code"], first["message"]) == (second["code"], second["message"])


def test_logout_kills_the_session_even_for_a_copied_cookie(client: TestClient) -> None:
    register(client)
    stolen = client.cookies[SESSION_COOKIE]

    assert client.post("/api/v1/auth/logout").status_code == 204
    assert SESSION_COOKIE not in client.cookies

    client.cookies.set(SESSION_COOKIE, stolen)
    assert client.get("/api/v1/auth/me").status_code == 401


@pytest.mark.parametrize("cookie", [None, "made-up"])
def test_me_needs_a_real_session(client: TestClient, cookie: str | None) -> None:
    if cookie:
        client.cookies.set(SESSION_COOKIE, cookie)
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.anyio
async def test_expired_session_is_rejected(client: TestClient, db: AsyncSession) -> None:
    register(client)
    await db.execute(
        update(UserSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    await db.commit()
    assert client.get("/api/v1/auth/me").status_code == 401


@pytest.mark.anyio
async def test_database_never_holds_the_real_secrets(client: TestClient, db: AsyncSession) -> None:
    register(client)
    password_hash = await db.scalar(select(User.password_hash))
    token_hash = await db.scalar(select(UserSession.token_hash))
    assert password_hash is not None and password_hash.startswith("$argon2id$")
    assert token_hash != client.cookies[SESSION_COOKIE].encode()


def test_short_password_is_rejected(client: TestClient) -> None:
    response = client.post("/api/v1/auth/register", json={**MARIA, "password": "short"})
    assert response.status_code == 422
    assert "short" not in response.text


@pytest.mark.parametrize(
    ("origin", "status"),
    [("https://evil.example", 403), ("null", 403), ("http://localhost:5173", 204)],
)
def test_other_websites_cannot_act_as_you(client: TestClient, origin: str, status: int) -> None:
    register(client)
    response = client.post("/api/v1/auth/logout", headers={"Origin": origin})
    assert response.status_code == status


def test_too_many_attempts_are_blocked(client: TestClient) -> None:
    wrong = {**MARIA, "password": "wrong"}
    statuses = [client.post("/api/v1/auth/login", json=wrong).status_code for _ in range(11)]
    assert statuses == [401] * 10 + [429]

    blocked = client.post("/api/v1/auth/login", json=wrong)
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
    assert 1 <= int(blocked.headers["Retry-After"]) <= 60
