"""Turns a search into ClinicalTrials.gov parameters, and its reply into our results."""

import re
from hashlib import sha256
from math import asin, cos, radians, sin, sqrt

import httpx
from redis.asyncio import Redis

from app.integrations.ctgov_client import Study, search_studies
from app.integrations.us_cities import US_CITIES
from app.schemas.trial import NearestSite, Trial, TrialResults, TrialSearch

PAGE_SIZE = 10
CACHE_SECONDS = 600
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


def to_trial(study: Study, city: str | None) -> Trial:
    # A recruiting trial can have sites that are closed or haven't opened yet.
    sites = [site for site in study.sites if site.status == "RECRUITING"]
    nearest = None
    if city:
        nearest = min(
            (
                NearestSite(
                    facility=site.facility,
                    place=", ".join(filter(None, [site.city, site.state or site.country])),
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
