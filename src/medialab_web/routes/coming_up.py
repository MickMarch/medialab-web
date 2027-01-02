"""Coming Up: when everything that was added can be watched."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Path, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from medialab_contracts import (
    GROUP_ITEMS_MAX,
    AttentionAction,
    AttentionResult,
    CancelResult,
    MediaType,
)

from medialab_web.auth import require_session
from medialab_web.client import OrchestratorClient
from medialab_web.coming_up import count_attention, has_progress, page_context
from medialab_web.constants import (
    ATTENTION_COUNT_PATH,
    ATTENTION_PATH,
    COMING_UP_CHANGED_EVENT,
    COMING_UP_PARTIAL_PATH,
    COMING_UP_PATH,
    COMING_UP_TITLE_PATH,
    GROUP_ANSWER_PATH,
    JOBS_ACTIVE_REFRESH_SECONDS,
    JOBS_REFRESH_SECONDS,
    OLD_COMING_UP_PATHS,
)
from medialab_web.deps import get_client
from medialab_web.rendering import failure_dialog, render
from medialab_web.schemas.errors import GatewayError

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
# It becomes part of the address at the gateway.
_ITEM_ID_PATTERN = r"^[A-Za-z0-9-]{1,100}$"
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


@router.post(ATTENTION_PATH, response_class=HTMLResponse)
async def deal_with(
    request: Request,
    item_id: Annotated[str, Path(pattern=_ITEM_ID_PATTERN)],
    action: AttentionAction,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    """The gateway knows who may do what about which item."""
    return await _outcome(request, client, await client.deal_with(item_id, action))


@router.post(GROUP_ANSWER_PATH, response_class=HTMLResponse)
async def deal_with_several(
    request: Request,
    media_type: MediaType,
    tmdb_id: int,
    action: AttentionAction,
    item_ids: Annotated[list[str], Form(min_length=1, max_length=GROUP_ITEMS_MAX)],
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    """One answer for what the visitor saw in a group."""
    result = await client.deal_with_several(media_type, tmdb_id, item_ids, action)
    return await _outcome(request, client, result)


async def _outcome(
    request: Request, client: OrchestratorClient, result: AttentionResult | GatewayError | None
) -> HTMLResponse:
    if not isinstance(result, AttentionResult):
        detail = result.detail if isinstance(result, GatewayError) else _NO_ANSWER
        refusal = failure_dialog(request, detail)
        # Somebody else may have dealt with it, or it was tried and is still there.
        refusal.headers["HX-Trigger"] = COMING_UP_CHANGED_EVENT
        return refusal
    context = await _context(client)
    return render(request, "partials/attention_outcome.html", {**context, "outcome": result.text})


@router.get(ATTENTION_COUNT_PATH, response_class=HTMLResponse)
async def attention_count(request: Request, client: OrchestratorClient = _CLIENT) -> HTMLResponse:
    """How much the visitor can do something about, for the menu."""
    items = await client.attention()
    count = count_attention(items or [])
    return render(request, "partials/attention_count.html", {"count": count})
