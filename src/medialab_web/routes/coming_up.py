"""Coming Up: when everything that was added can be watched."""

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from medialab_web.auth import require_session
from medialab_web.client import OrchestratorClient
from medialab_web.coming_up import has_progress, page_context
from medialab_web.constants import (
    COMING_UP_PARTIAL_PATH,
    COMING_UP_PATH,
    JOBS_ACTIVE_REFRESH_SECONDS,
    JOBS_REFRESH_SECONDS,
    OLD_COMING_UP_PATHS,
)
from medialab_web.deps import get_client
from medialab_web.rendering import render

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)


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
