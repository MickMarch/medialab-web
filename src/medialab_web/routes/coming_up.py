"""Coming Up: when everything that was added can be watched."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from medialab_contracts import CancelResult, MediaType, OverLimitDecision

from medialab_web.auth import require_admin, require_session
from medialab_web.client import OrchestratorClient
from medialab_web.coming_up import has_progress, page_context
from medialab_web.constants import (
    COMING_UP_PARTIAL_PATH,
    COMING_UP_PATH,
    COMING_UP_TITLE_PATH,
    JOBS_ACTIVE_REFRESH_SECONDS,
    JOBS_REFRESH_SECONDS,
    OLD_COMING_UP_PATHS,
    OVER_LIMIT_PATH,
)
from medialab_web.deps import get_client
from medialab_web.rendering import failure_dialog, render
from medialab_web.schemas.errors import GatewayError

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_NO_ANSWER = "The gateway did not answer. Reload the page to see what is left."


async def old_address() -> RedirectResponse:
    return RedirectResponse(COMING_UP_PATH, status_code=status.HTTP_308_PERMANENT_REDIRECT)


for _path in OLD_COMING_UP_PATHS:
    router.add_api_route(_path, old_address, include_in_schema=False)


async def _context(client: OrchestratorClient) -> dict[str, object]:
    page = await client.coming_up()
    if page is None:
        return {"page": None, "refresh_seconds": JOBS_REFRESH_SECONDS}
    is_active = has_progress(page)
    refresh = JOBS_ACTIVE_REFRESH_SECONDS if is_active else JOBS_REFRESH_SECONDS
    return {**page_context(page), "refresh_seconds": refresh}


@router.get(COMING_UP_PATH, response_class=HTMLResponse)
async def coming_up_page(request: Request, client: OrchestratorClient = _CLIENT) -> HTMLResponse:
    return render(request, "coming_up.html", await _context(client))


@router.get(COMING_UP_PARTIAL_PATH, response_class=HTMLResponse)
async def coming_up(request: Request, client: OrchestratorClient = _CLIENT) -> HTMLResponse:
    return render(request, "partials/coming_up.html", await _context(client))


@router.delete(COMING_UP_TITLE_PATH, response_class=HTMLResponse)
async def call_off(
    request: Request, media_type: MediaType, tmdb_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    """Whoever added a title that is not ready yet does not want it anymore."""
    result = await client.cancel_title(media_type, tmdb_id)
    if not isinstance(result, CancelResult):
        detail = result.detail if isinstance(result, GatewayError) else _NO_ANSWER
        return failure_dialog(request, detail)
    return await coming_up(request, client)


@router.post(OVER_LIMIT_PATH, response_class=HTMLResponse, dependencies=[Depends(require_admin)])
async def decide_over_limit(
    request: Request,
    media_type: MediaType,
    tmdb_id: int,
    decision: Annotated[OverLimitDecision, Form()],
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    done = await client.decide_over_limit(media_type, tmdb_id, decision)
    if isinstance(done, GatewayError):
        return failure_dialog(request, done.detail)
    if not done:
        return failure_dialog(request, _NO_ANSWER)
    return await coming_up(request, client)
