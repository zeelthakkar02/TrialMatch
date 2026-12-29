"""Searching trials, with a fake ClinicalTrials.gov in place of the real one."""

from collections.abc import Callable
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.integration.conftest import register

SEARCH = {"condition": "type 2 diabetes", "city": "San Francisco, CA"}


def site(city: str, lat: float, lon: float, status: str = "RECRUITING") -> dict[str, Any]:
    point = {"lat": lat, "lon": lon}
    return {"facility": f"{city} Clinic", "status": status, "city": city, "geoPoint": point}


FULL = {
    "identificationModule": {"nctId": "NCT00000001", "briefTitle": "A diabetes study"},
    "eligibilityModule": {"sex": "ALL", "minimumAge": "18 Years"},
    "designModule": {"phases": ["PHASE2", "PHASE3"]},
    "contactsLocationsModule": {
        "locations": [
            site("Los Angeles", 34.05, -118.24),
            site("Oakland", 37.80, -122.27),
            site("San Francisco", 37.77, -122.42, status="COMPLETED"),
        ]
    },
}
SPARSE = {"identificationModule": {"nctId": "NCT00000002", "briefTitle": "Few details"}}
PAGE = {
    "totalCount": 12,
    "nextPageToken": "page-2",
    "studies": [{"protocolSection": FULL}, {"protocolSection": SPARSE}],
}

Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def requests(app: FastAPI, client: TestClient) -> list[httpx.Request]:
    """Logs in, and lists every request that reaches the fake ClinicalTrials.gov."""
    register(client, "maria@example.com")
    return use_fake(app, lambda _: httpx.Response(200, json=PAGE))


def use_fake(app: FastAPI, reply: Handler) -> list[httpx.Request]:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply(request)

    app.state.http = httpx.AsyncClient(
        base_url="https://trials.test/api/v2/", transport=httpx.MockTransport(handle)
    )
    return seen


def test_search_returns_trials(client: TestClient, requests: list[httpx.Request]) -> None:
    response = client.post("/api/v1/trials/search", json=SEARCH)
    assert response.status_code == 200
    body = response.json()
    assert (body["total"], body["next_page_token"]) == (12, "page-2")

    full, sparse = body["trials"]
    assert full["nct_id"] == "NCT00000001"
    assert (full["min_age"], full["max_age"]) == ("18 Years", None)
    # The San Francisco site is closest, but it no longer takes patients.
    assert full["nearest_site"] == {
        "facility": "Oakland Clinic",
        "place": "Oakland",
        "distance_miles": 8,
    }
    assert full["recruiting_sites"] == 2
    assert (sparse["conditions"], sparse["nearest_site"]) == ([], None)

    assert requests[0].url.path == "/api/v2/studies"
    assert requests[0].url.params["query.cond"] == "type 2 diabetes"


def test_the_next_page_has_no_total(app: FastAPI, client: TestClient) -> None:
    register(client, "maria@example.com")
    seen = use_fake(
        app, lambda _: httpx.Response(200, json={"studies": [{"protocolSection": SPARSE}]})
    )
    response = client.post("/api/v1/trials/search", json={**SEARCH, "page_token": "page-2"})
    assert response.status_code == 200
    body = response.json()
    assert (body["total"], body["next_page_token"], len(body["trials"])) == (None, None, 1)
    assert seen[0].url.params["pageToken"] == "page-2"


def test_a_repeated_search_uses_the_saved_answer(
    client: TestClient, requests: list[httpx.Request]
) -> None:
    first = client.post("/api/v1/trials/search", json=SEARCH)
    again = client.post("/api/v1/trials/search", json=SEARCH)
    assert again.json() == first.json()
    assert len(requests) == 1

    client.post("/api/v1/trials/search", json={**SEARCH, "age": 58})
    assert len(requests) == 2


def fail_to_connect(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectTimeout("too slow", request=request)


@pytest.mark.parametrize(
    ("reply", "calls"),
    [
        (lambda _: httpx.Response(500), 2),  # may work the second time
        (fail_to_connect, 2),
        (lambda _: httpx.Response(429), 1),  # asking again would make it worse
        (lambda _: httpx.Response(200, text="<html>"), 1),
    ],
)
def test_a_failing_website_gives_a_clear_error(
    app: FastAPI,
    client: TestClient,
    requests: list[httpx.Request],
    capsys: pytest.CaptureFixture[str],
    reply: Handler,
    calls: int,
) -> None:
    seen = use_fake(app, reply)
    response = client.post("/api/v1/trials/search", json=SEARCH)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "TRIALS_UNAVAILABLE"
    assert len(seen) == calls
    logs = capsys.readouterr().out
    assert "ctgov_failed" in logs
    assert "diabetes" not in logs  # what a patient searches for is private

    use_fake(app, lambda _: httpx.Response(200, json=PAGE))  # failures aren't saved
    assert client.post("/api/v1/trials/search", json=SEARCH).status_code == 200


def test_a_short_problem_is_retried(
    app: FastAPI, client: TestClient, requests: list[httpx.Request]
) -> None:
    replies = iter([httpx.Response(502), httpx.Response(200, json=PAGE)])
    use_fake(app, lambda _: next(replies))
    assert client.post("/api/v1/trials/search", json=SEARCH).status_code == 200


def test_searching_needs_a_login_and_valid_details(app: FastAPI, client: TestClient) -> None:
    seen = use_fake(app, lambda _: httpx.Response(200, json=PAGE))
    assert client.post("/api/v1/trials/search", json=SEARCH).status_code == 401
    assert client.get("/api/v1/trials/cities").status_code == 401

    register(client, "maria@example.com")
    bad = client.post("/api/v1/trials/search", json={**SEARCH, "city": "Atlantis"})
    assert (bad.status_code, bad.json()["error"]["code"]) == (422, "VALIDATION_ERROR")
    assert "San Francisco, CA" in client.get("/api/v1/trials/cities").json()
    assert seen == []


def test_too_many_searches_are_stopped(client: TestClient, requests: list[httpx.Request]) -> None:
    for _ in range(20):
        assert client.post("/api/v1/trials/search", json=SEARCH).status_code == 200
    blocked = client.post("/api/v1/trials/search", json=SEARCH)
    assert (blocked.status_code, blocked.json()["error"]["code"]) == (429, "RATE_LIMITED")
