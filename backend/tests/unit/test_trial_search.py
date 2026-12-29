import pytest
from pydantic import ValidationError

from app.integrations.us_cities import US_CITIES
from app.schemas.trial import TrialSearch
from app.services.trial_service import build_params, miles_between


def test_only_the_condition_is_required() -> None:
    params = build_params(TrialSearch(condition=" Asthma "))
    assert params["query.cond"] == "asthma"
    assert params["filter.overallStatus"] == "RECRUITING"
    assert not {"filter.advanced", "filter.geo", "pageToken"} & params.keys()


def test_every_detail_becomes_a_filter() -> None:
    search = TrialSearch(
        condition="type 2 diabetes",
        age=58,
        sex="FEMALE",
        city="San Francisco, CA",
        radius_miles=100,
        page_token="next",
    )
    params = build_params(search)
    assert params["filter.advanced"] == (
        "(AREA[MinimumAge]RANGE[MIN, 58 years] OR AREA[MinimumAge]MISSING)"
        " AND (AREA[MaximumAge]RANGE[58 years, MAX] OR AREA[MaximumAge]MISSING)"
        " AND AREA[Sex](ALL OR FEMALE)"
    )
    assert params["filter.geo"] == "distance(37.7749,-122.4194,100mi)"
    assert params["pageToken"] == "next"


def test_age_zero_is_an_age() -> None:
    assert "0 years" in build_params(TrialSearch(condition="asthma", age=0))["filter.advanced"]


@pytest.mark.parametrize(
    ("typed", "sent"),
    [
        ('asthma" OR AREA[Sex]MALE ((', "asthma or area sex male"),
        ("Crohn's disease", "crohn's disease"),
        ("Non-small cell lung cancer", "non-small cell lung cancer"),
        ("Sjögren & lupus", "sjögren lupus"),
    ],
)
def test_the_condition_cannot_contain_search_commands(typed: str, sent: str) -> None:
    assert build_params(TrialSearch(condition=typed))["query.cond"] == sent


@pytest.mark.parametrize(
    "bad",
    [
        {"condition": " "},
        {"condition": "123"},
        {"condition": "x" * 201},
        {"condition": "asthma", "age": 121},
        {"condition": "asthma", "sex": "ALL) OR"},
        {"condition": "asthma", "city": "Atlantis"},
        {"condition": "asthma", "radius_miles": 9999},
    ],
)
def test_bad_searches_are_rejected(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TrialSearch.model_validate(bad)


def test_miles_between_cities() -> None:
    distance = miles_between(US_CITIES["San Francisco, CA"], US_CITIES["Los Angeles, CA"])
    assert distance == pytest.approx(347, abs=3)
