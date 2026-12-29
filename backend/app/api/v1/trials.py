"""Search recruiting trials on ClinicalTrials.gov."""

from fastapi import APIRouter, Depends, Request

from app.core.deps import CurrentUser, Db
from app.core.rate_limit import rate_limit
from app.integrations.us_cities import US_CITIES
from app.schemas.trial import TrialResults, TrialSearch
from app.services import trial_service

router = APIRouter(prefix="/trials", tags=["trials"])


@router.get("/cities")
async def list_cities(user: CurrentUser) -> list[str]:
    return list(US_CITIES)


# POST, although it only reads: a GET would put health details in the address,
# where browser history and server logs keep them.
@router.post(
    "/search",
    dependencies=[Depends(rate_limit("search_trials", max_requests=20, window_seconds=60))],
)
async def search_trials(
    search: TrialSearch, request: Request, user: CurrentUser, db: Db
) -> TrialResults:
    await db.close()  # don't hold a database connection while waiting for another website
    state = request.app.state
    return await trial_service.search_trials(state.http, state.redis, search)
