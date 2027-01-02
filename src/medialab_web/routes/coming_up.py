"""Coming Up: when everything that was added can be watched."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Path, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from medialab_contracts import (
    GROUP_ITEMS_MAX,
    AttentionAction,
    AttentionResult,
    CancelResult,
    EpisodeKey,
    MediaType,
    OptionsSearchRequest,
    SearchOption,
)
from pydantic import StringConstraints, ValidationError

from medialab_web.auth import require_admin, require_session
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
    OPTIONS_ACCEPT_PATH,
    OPTIONS_SEARCH_PATH,
)
from medialab_web.deps import get_client
from medialab_web.rendering import failure_dialog, render
from medialab_web.schemas.errors import GatewayError

router = APIRouter(dependencies=[Depends(require_session)])
_FOR_ADMINS = [Depends(require_admin)]

_CLIENT = Depends(get_client)
# It becomes part of the address at the gateway.
_ITEM_ID_PATTERN = r"^[A-Za-z0-9-]{1,100}$"
_EPISODE_CODE = r"^\d{1,5}x\d{1,5}$"
_NOTHING_ASKED = "There is nothing to look for."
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


@router.post(OPTIONS_SEARCH_PATH, response_class=HTMLResponse, dependencies=_FOR_ADMINS)
async def search_with_options(
    request: Request,
    media_type: MediaType,
    tmdb_id: int,
    options: Annotated[list[SearchOption], Form(min_length=1)],
    item_ids: Annotated[list[str], Form(max_length=GROUP_ITEMS_MAX)] = [],  # noqa: B006
    episodes: Annotated[
        list[Annotated[str, StringConstraints(pattern=_EPISODE_CODE)]],
        Form(max_length=GROUP_ITEMS_MAX),
    ] = [],  # noqa: B006
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    """Looks for other copies; nothing starts yet. ``episodes`` are like ``6x11``."""
    keys = [tuple(map(int, code.split("x"))) for code in episodes]
    try:
        asked = OptionsSearchRequest(
            item_ids=item_ids,
            episodes=[EpisodeKey(season=season, episode=episode) for season, episode in keys],
            options=options,
        )
    except ValidationError:
        return failure_dialog(request, _NOTHING_ASKED)
    result = await client.search_with_options(media_type, tmdb_id, asked)
    return await _outcome(request, client, result)


@router.post(OPTIONS_ACCEPT_PATH, response_class=HTMLResponse, dependencies=_FOR_ADMINS)
async def accept_found(
    request: Request,
    media_type: MediaType,
    tmdb_id: int,
    search_id: Annotated[str, Form()],
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    result = await client.accept_found(media_type, tmdb_id, search_id)
    return await _outcome(request, client, result)


@router.delete(OPTIONS_SEARCH_PATH, response_class=HTMLResponse, dependencies=_FOR_ADMINS)
async def forget_search(
    request: Request, media_type: MediaType, tmdb_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    return await _outcome(request, client, await client.forget_search(media_type, tmdb_id))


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
