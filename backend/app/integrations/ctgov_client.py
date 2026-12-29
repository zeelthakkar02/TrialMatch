"""Talks to the public ClinicalTrials.gov API (version 2, no key needed)."""

import re
from http import HTTPStatus
from typing import Annotated, Any

import httpx
import structlog
from pydantic import AfterValidator, AliasPath, BaseModel, Field, TypeAdapter
from tenacity import (
    AsyncRetrying,
    retry_if_exception,
    stop_after_attempt,
    wait_random_exponential,
)

from app.core.errors import AppError

log = structlog.get_logger()

BASE_URL = "https://clinicaltrials.gov/api/v2/"
TIMEOUT = httpx.Timeout(10, connect=5)

# Ask only for what we show. A full record can be hundreds of times larger.
FIELDS = (
    "NCTId,BriefTitle,BriefSummary,Condition,Phase,LeadSponsorName,Sex,MinimumAge,MaximumAge,"
    "LocationFacility,LocationStatus,LocationCity,LocationState,LocationCountry,LocationGeoPoint"
)

# One trial, with everything its page shows.
DETAIL_FIELDS = (
    f"{FIELDS},OverallStatus,StudyType,EnrollmentCount,StartDate,CompletionDate,"
    "LastUpdatePostDate,EligibilityCriteria,HealthyVolunteers,InterventionType,InterventionName,"
    "InterventionDescription,CentralContactName,CentralContactPhone,CentralContactEMail"
)


def unescape(text: str) -> str:
    r"""The API writes Markdown, so "<5%" arrives as "\<5%"."""
    return re.sub(r"\\([^\w\s])", r"\1", text)


Prose = Annotated[str, AfterValidator(unescape)]


class Site(BaseModel):
    facility: str | None = None
    status: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    lat: float | None = Field(None, validation_alias=AliasPath("geoPoint", "lat"))
    lon: float | None = Field(None, validation_alias=AliasPath("geoPoint", "lon"))


def _path(*keys: str) -> AliasPath:
    """Where a value sits in the API's nested JSON."""
    return AliasPath("protocolSection", *keys)


class Study(BaseModel):
    """One trial, flattened. Researchers may leave most fields empty."""

    nct_id: str = Field(validation_alias=_path("identificationModule", "nctId"))
    title: str = Field(validation_alias=_path("identificationModule", "briefTitle"))
    summary: Prose | None = Field(None, validation_alias=_path("descriptionModule", "briefSummary"))
    conditions: list[str] = Field([], validation_alias=_path("conditionsModule", "conditions"))
    phases: list[str] = Field([], validation_alias=_path("designModule", "phases"))
    sponsor: str | None = Field(
        None, validation_alias=_path("sponsorCollaboratorsModule", "leadSponsor", "name")
    )
    sex: str | None = Field(None, validation_alias=_path("eligibilityModule", "sex"))
    min_age: str | None = Field(None, validation_alias=_path("eligibilityModule", "minimumAge"))
    max_age: str | None = Field(None, validation_alias=_path("eligibilityModule", "maximumAge"))
    sites: list[Site] = Field([], validation_alias=_path("contactsLocationsModule", "locations"))


class Treatment(BaseModel):
    type: str | None = None
    name: str
    description: Prose | None = None


class Contact(BaseModel):
    name: str | None = None
    phone: str | None = None
    email: str | None = None


class StudyDetail(Study):
    status: str | None = Field(None, validation_alias=_path("statusModule", "overallStatus"))
    participants: int | None = Field(
        None, validation_alias=_path("designModule", "enrollmentInfo", "count")
    )
    start_date: str | None = Field(
        None, validation_alias=_path("statusModule", "startDateStruct", "date")
    )
    completion_date: str | None = Field(
        None, validation_alias=_path("statusModule", "completionDateStruct", "date")
    )
    last_update: str | None = Field(
        None, validation_alias=_path("statusModule", "lastUpdatePostDateStruct", "date")
    )
    eligibility: str = Field("", validation_alias=_path("eligibilityModule", "eligibilityCriteria"))
    healthy_volunteers: bool | None = Field(
        None, validation_alias=_path("eligibilityModule", "healthyVolunteers")
    )
    treatments: list[Treatment] = Field(
        [], validation_alias=_path("armsInterventionsModule", "interventions")
    )
    contacts: list[Contact] = Field(
        [], validation_alias=_path("contactsLocationsModule", "centralContacts")
    )


class StudyPage(BaseModel):
    # Only the first page of a search states the total.
    total: int | None = Field(None, validation_alias="totalCount")
    studies: list[Study]
    next_page_token: str | None = Field(None, validation_alias="nextPageToken")


def _is_temporary(error: BaseException) -> bool:
    """Worth one more try. Not for 429: asking again would only make that worse."""
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.is_server_error
    return isinstance(error, httpx.TransportError)


class TrialsUnavailable(AppError):
    def __init__(self) -> None:
        super().__init__(
            "TRIALS_UNAVAILABLE",
            HTTPStatus.SERVICE_UNAVAILABLE,
            "ClinicalTrials.gov isn't answering right now. Please try again in a minute.",
        )


async def _get[T](
    http: httpx.AsyncClient, path: str, params: dict[str, str], shape: type[T]
) -> T | None:
    """One request, checked against the shape we expect. None means "it doesn't exist"."""
    try:
        async for attempt in AsyncRetrying(
            retry=retry_if_exception(_is_temporary),
            stop=stop_after_attempt(2),
            wait=wait_random_exponential(max=1),
            reraise=True,
        ):
            with attempt:
                response = await http.get(path, params=params)
                if response.status_code == HTTPStatus.NOT_FOUND:
                    return None
                response.raise_for_status()
        return TypeAdapter(shape).validate_json(response.content)
    except (httpx.HTTPError, ValueError) as error:  # ValueError: a reply in an unexpected shape
        # Log the kind of failure only. The address contains what the patient searched for.
        status = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else None
        log.warning("ctgov_failed", error_type=type(error).__name__, status=status)
        raise TrialsUnavailable from None


async def search_studies(http: httpx.AsyncClient, params: dict[str, str]) -> StudyPage:
    page = await _get(http, "studies", {**params, "fields": FIELDS}, StudyPage)
    if page is None:  # a search always exists, so the API itself must have moved
        raise TrialsUnavailable
    return page


async def get_study(http: httpx.AsyncClient, nct_id: str) -> dict[str, Any] | None:
    """The trial as the API sent it, or None if there is no such trial."""
    return await _get(http, f"studies/{nct_id}", {"fields": DETAIL_FIELDS}, dict[str, Any])
