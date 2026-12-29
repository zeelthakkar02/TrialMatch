"""Reading one trial, with a fake ClinicalTrials.gov in place of the real one."""

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from tests.integration.conftest import register
from tests.integration.test_trials_api import site, use_fake

URL = "/api/v1/trials/NCT00000001"


def study(title: str = "A diabetes study") -> dict[str, Any]:
    return {
        "protocolSection": {
            "identificationModule": {"nctId": "NCT00000001", "briefTitle": title},
            "statusModule": {
                "overallStatus": "RECRUITING",
                "lastUpdatePostDateStruct": {"date": "2026-04-20"},
            },
            "descriptionModule": {"briefSummary": r"For HbA1c \>7%."},
            "eligibilityModule": {
                "eligibilityCriteria": "Inclusion Criteria:\n\n* HbA1c \\>7%\n\n"
                "Exclusion Criteria:\n\n* Pregnancy"
            },
            "armsInterventionsModule": {"interventions": [{"type": "DRUG", "name": "Metformin"}]},
            "contactsLocationsModule": {
                "centralContacts": [{"name": "Study desk", "phone": "555-0100"}],
                "locations": [
                    site("Boston", 42.36, -71.06, status="COMPLETED"),
                    site("Oakland", 37.80, -122.27),
                ],
            },
        }
    }


@pytest.fixture
def logged_in(client: TestClient) -> TestClient:
    register(client, "maria@example.com")
    return client


def make_saved_copy_old(app: FastAPI) -> None:
    url = app.state.engine.url.set(drivername="postgresql+psycopg")
    engine = create_engine(url, poolclass=NullPool)
    with engine.begin() as connection:
        old = datetime.now(UTC) - timedelta(days=2)
        connection.execute(text("UPDATE trials SET fetched_at = :old"), {"old": old})


def test_a_trial_shows_its_rules_and_sites(app: FastAPI, logged_in: TestClient) -> None:
    seen = use_fake(app, lambda _: httpx.Response(200, json=study()))
    body = logged_in.get(URL).json()

    assert seen[0].url.path == "/api/v2/studies/NCT00000001"
    assert body["summary"] == "For HbA1c >7%."
    assert body["last_update"] == "2026-04-20"
    assert body["rule_groups"] == [
        {
            "kind": "inclusion",
            "heading": "Inclusion Criteria",
            "rules": [{"text": "HbA1c >7%", "level": 0}],
        },
        {
            "kind": "exclusion",
            "heading": "Exclusion Criteria",
            "rules": [{"text": "Pregnancy", "level": 0}],
        },
    ]
    assert [(site["place"], site["recruiting"]) for site in body["sites"]] == [
        ("Oakland", True),
        ("Boston", False),
    ]
    assert body["treatments"][0]["name"] == "Metformin"
    assert body["contacts"][0]["phone"] == "555-0100"


def test_a_saved_trial_is_used_for_a_day_then_refreshed(
    app: FastAPI, logged_in: TestClient
) -> None:
    seen = use_fake(app, lambda _: httpx.Response(200, json=study()))
    first = logged_in.get(URL)
    assert logged_in.get(URL).json() == first.json()
    assert len(seen) == 1

    make_saved_copy_old(app)
    use_fake(app, lambda _: httpx.Response(200, json=study("New title")))
    assert logged_in.get(URL).json()["title"] == "New title"


def test_an_old_copy_is_better_than_an_error(app: FastAPI, logged_in: TestClient) -> None:
    use_fake(app, lambda _: httpx.Response(503))
    response = logged_in.get(URL)
    assert (response.status_code, response.json()["error"]["code"]) == (503, "TRIALS_UNAVAILABLE")

    use_fake(app, lambda _: httpx.Response(200, json=study()))
    saved = logged_in.get(URL).json()
    make_saved_copy_old(app)
    use_fake(app, lambda _: httpx.Response(503))
    old = logged_in.get(URL)
    assert old.status_code == 200
    assert old.json()["title"] == saved["title"]
    assert old.json()["fetched_at"] < saved["fetched_at"]  # the page can show how old it is


def test_unknown_trials_and_strangers(app: FastAPI, client: TestClient) -> None:
    seen = use_fake(app, lambda _: httpx.Response(404, text="NCT number not found"))
    assert client.get(URL).status_code == 401
    register(client, "maria@example.com")

    assert client.get("/api/v1/trials/..%2Fversion").status_code == 404
    assert client.get("/api/v1/trials/NCT1").json()["error"]["code"] == "VALIDATION_ERROR"
    assert seen == []

    response = client.get(URL)
    assert (response.status_code, response.json()["error"]["code"]) == (404, "TRIAL_NOT_FOUND")
    assert len(seen) == 1
