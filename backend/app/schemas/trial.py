"""The shape of trial searches and results."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from app.integrations.ctgov_client import Contact, Treatment
from app.integrations.us_cities import US_CITIES
from app.services.eligibility import RuleGroup


def _has_letters(value: str) -> str:
    if not any(character.isalpha() for character in value):
        raise ValueError("must contain letters")
    return value


def _known_city(value: str) -> str:
    if value not in US_CITIES:
        raise ValueError("unknown city")
    return value


class TrialSearch(BaseModel):
    """What to search for. A field left out means "don't filter by this"."""

    condition: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=2, max_length=200),
        AfterValidator(_has_letters),
    ]
    age: int | None = Field(None, ge=0, le=120)
    sex: Literal["FEMALE", "MALE"] | None = None
    city: Annotated[str, AfterValidator(_known_city)] | None = None
    radius_miles: Literal[25, 50, 100, 250] = 50
    page_token: str | None = Field(None, max_length=200)


class NearestSite(BaseModel):
    facility: str | None
    place: str
    distance_miles: int


class Trial(BaseModel):
    nct_id: str
    title: str
    summary: str | None
    conditions: list[str]
    phases: list[str]
    sponsor: str | None
    sex: str | None
    min_age: str | None
    max_age: str | None
    recruiting_sites: int
    nearest_site: NearestSite | None


class TrialResults(BaseModel):
    total: int | None  # only on the first page
    trials: list[Trial]
    next_page_token: str | None


class TrialSite(BaseModel):
    facility: str | None
    place: str
    recruiting: bool


class TrialDetail(BaseModel):
    nct_id: str
    title: str
    summary: str | None
    conditions: list[str]
    phases: list[str]
    sponsor: str | None
    sex: str | None
    min_age: str | None
    max_age: str | None
    healthy_volunteers: bool | None
    status: str | None
    participants: int | None
    start_date: str | None
    completion_date: str | None
    last_update: str | None  # by the researchers
    fetched_at: datetime  # by us
    rule_groups: list[RuleGroup]  # in the order the researchers wrote them
    treatments: list[Treatment]
    contacts: list[Contact]
    sites: list[TrialSite]  # recruiting ones first
