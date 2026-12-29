"""Turns a search into ClinicalTrials.gov parameters, and its reply into our results."""

import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from http import HTTPStatus
from math import asin, cos, radians, sin, sqrt

import httpx
from redis.asyncio import Redis
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import Trial as SavedTrial
from app.integrations.ctgov_client import (
    Site,
    Study,
    StudyDetail,
    TrialsUnavailable,
    get_study,
    search_studies,
)
from app.integrations.us_cities import US_CITIES
from app.schemas.trial import (
    NearestSite,
    Trial,
    TrialDetail,
    TrialResults,
    TrialSearch,
    TrialSite,
)
from app.services.eligibility import split_eligibility

PAGE_SIZE = 10
CACHE_SECONDS = 600
TRIAL_MAX_AGE = timedelta(days=1)  # researchers change a trial rarely, but it can close
EARTH_RADIUS_MILES = 3959


def build_params(search: TrialSearch) -> dict[str, str]:
    """The same search always gives the same parameters. Only these parameters are ever sent."""
    # The API reads this text as a query language, where brackets, quotes and capitals like NOT
    # have a meaning. Keep only what the name of a condition needs.
    condition = " ".join(re.sub(r"[^\w\s'/-]", " ", search.condition).lower().split())
    params = {
        "query.cond": condition,
        "filter.overallStatus": "RECRUITING",
        "countTotal": "true",
        "pageSize": str(PAGE_SIZE),
    }

    rules = []
    if search.age is not None:
        # MISSING: a trial that states no limit accepts any age, so it must stay in the results.
        years = f"{search.age} years"
        rules.append(f"(AREA[MinimumAge]RANGE[MIN, {years}] OR AREA[MinimumAge]MISSING)")
        rules.append(f"(AREA[MaximumAge]RANGE[{years}, MAX] OR AREA[MaximumAge]MISSING)")
    if search.sex:
        rules.append(f"AREA[Sex](ALL OR {search.sex})")
    if rules:
        params["filter.advanced"] = " AND ".join(rules)

    if search.city:
        lat, lon = US_CITIES[search.city]
        params["filter.geo"] = f"distance({lat},{lon},{search.radius_miles}mi)"
    if search.page_token:
        params["pageToken"] = search.page_token
    return params


def miles_between(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distance along the Earth's surface (haversine formula)."""
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(h))


def _place(site: Site) -> str:
    return ", ".join(filter(None, [site.city, site.state or site.country]))


def to_trial(study: Study, city: str | None) -> Trial:
    # A recruiting trial can have sites that are closed or haven't opened yet.
    sites = [site for site in study.sites if site.status == "RECRUITING"]
    nearest = None
    if city:
        nearest = min(
            (
                NearestSite(
                    facility=site.facility,
                    place=_place(site),
                    distance_miles=round(miles_between(US_CITIES[city], (site.lat, site.lon))),
                )
                for site in sites
                if site.lat is not None and site.lon is not None
            ),
            key=lambda site: site.distance_miles,
            default=None,
        )
    return Trial(
        **study.model_dump(exclude={"sites"}), recruiting_sites=len(sites), nearest_site=nearest
    )


async def search_trials(http: httpx.AsyncClient, redis: Redis, search: TrialSearch) -> TrialResults:
    # ClinicalTrials.gov limits requests per server, and all our users share that limit.
    # The key is a hash, so nobody can read searches from the list of keys.
    key = f"trials:{sha256(search.model_dump_json().encode()).hexdigest()}"
    if cached := await redis.get(key):
        return TrialResults.model_validate_json(cached)

    page = await search_studies(http, build_params(search))
    results = TrialResults(
        total=page.total,
        trials=[to_trial(study, search.city) for study in page.studies],
        next_page_token=page.next_page_token,
    )
    await redis.set(key, results.model_dump_json(), ex=CACHE_SECONDS)
    return results


def to_detail(saved: SavedTrial) -> TrialDetail:
    study = StudyDetail.model_validate(saved.data)
    sites = [
        TrialSite(
            facility=site.facility, place=_place(site), recruiting=site.status == "RECRUITING"
        )
        for site in study.sites
    ]
    return TrialDetail(
        **study.model_dump(exclude={"sites", "eligibility"}),
        fetched_at=saved.fetched_at,
        rule_groups=split_eligibility(study.eligibility),
        sites=sorted(sites, key=lambda site: (not site.recruiting, site.place)),
    )


async def get_trial(db: AsyncSession, http: httpx.AsyncClient, nct_id: str) -> TrialDetail:
    """From our database if it is less than a day old, otherwise from ClinicalTrials.gov."""
    saved = await db.get(SavedTrial, nct_id)
    await db.close()  # don't hold a database connection while waiting for another website
    now = datetime.now(UTC)
    if saved and now - saved.fetched_at < TRIAL_MAX_AGE:
        return to_detail(saved)

    try:
        data = await get_study(http, nct_id)
    except TrialsUnavailable:
        if saved is None:
            raise
        return to_detail(saved)  # an older copy, shown with its date, is better than an error
    if data is None:
        raise AppError("TRIAL_NOT_FOUND", HTTPStatus.NOT_FOUND, "We couldn't find that trial.")

    fresh = {"data": data, "fetched_at": now}
    detail = to_detail(SavedTrial(nct_id=nct_id, **fresh))
    # Insert or replace in one statement, so two people opening the same trial can't collide.
    await db.execute(
        insert(SavedTrial)
        .values(nct_id=nct_id, **fresh)
        .on_conflict_do_update(index_elements=[SavedTrial.nct_id], set_=fresh)
    )
    await db.commit()
    return detail
