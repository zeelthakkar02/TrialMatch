"""Talks to the public ClinicalTrials.gov API (version 2, no key needed)."""

from http import HTTPStatus

import httpx
import structlog
from pydantic import AliasPath, BaseModel, Field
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
    summary: str | None = Field(None, validation_alias=_path("descriptionModule", "briefSummary"))
    conditions: list[str] = Field([], validation_alias=_path("conditionsModule", "conditions"))
    phases: list[str] = Field([], validation_alias=_path("designModule", "phases"))
    sponsor: str | None = Field(
        None, validation_alias=_path("sponsorCollaboratorsModule", "leadSponsor", "name")
    )
    sex: str | None = Field(None, validation_alias=_path("eligibilityModule", "sex"))
    min_age: str | None = Field(None, validation_alias=_path("eligibilityModule", "minimumAge"))
    max_age: str | None = Field(None, validation_alias=_path("eligibilityModule", "maximumAge"))
    sites: list[Site] = Field([], validation_alias=_path("contactsLocationsModule", "locations"))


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


async def search_studies(http: httpx.AsyncClient, params: dict[str, str]) -> StudyPage:
    try:
        async for attempt in AsyncRetrying(
            retry=retry_if_exception(_is_temporary),
            stop=stop_after_attempt(2),
            wait=wait_random_exponential(max=1),
            reraise=True,
        ):
            with attempt:
                response = await http.get("studies", params={**params, "fields": FIELDS})
                response.raise_for_status()
        return StudyPage.model_validate_json(response.content)
    except (httpx.HTTPError, ValueError) as error:  # ValueError: a reply in an unexpected shape
        # Log the kind of failure only. The address contains what the patient searched for.
        status = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else None
        log.warning("ctgov_failed", error_type=type(error).__name__, status=status)
        raise AppError(
            "TRIALS_UNAVAILABLE",
            HTTPStatus.SERVICE_UNAVAILABLE,
            "ClinicalTrials.gov isn't answering right now. Please try again in a minute.",
        ) from None
