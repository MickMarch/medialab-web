"""The library page: every title in Jellyfin, what is behind each, and
deleting a title, a season, an episode or several titles after showing every file."""

from collections import defaultdict
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, Path, Query, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, Response
from medialab_contracts import (
    LIBRARY_ITEM_ID_PATTERN,
    LIBRARY_PLANS_MAX,
    AttentionResult,
    LibraryDeleteRequest,
    LibraryFile,
    LibraryFilesResponse,
    LibraryPlansRequest,
    LibrarySelection,
    MediaType,
)
from pydantic import StringConstraints

from medialab_web import format as fmt
from medialab_web.auth import require_admin, require_session
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    COMING_UP_CHANGED_EVENT,
    DONE_WITH_LABEL,
    DONE_WITH_PATH,
    LIBRARY_DELETE_PATH,
    LIBRARY_DETAIL_PATH,
    LIBRARY_PATH,
    LIBRARY_PLAN_PATH,
    LIBRARY_PLANS_PATH,
    LIBRARY_POSTER_HEADERS,
    LIBRARY_POSTER_PATH,
    POSTER_TYPES,
)
from medialab_web.deps import get_client
from medialab_web.library_filters import (
    LENGTH_LABELS,
    SORT_LABELS,
    STATUS_LABELS,
    WATCHED_LABELS,
    LibraryQuery,
    choices_of,
)
from medialab_web.rendering import failure_dialog, outcome_dialog, render
from medialab_web.schemas.errors import GatewayError

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_ADMIN = [Depends(require_admin)]
_NO_ANSWER = "Jellyfin or the gateway is not reachable. Please try again."
_UNREACHABLE = "Jellyfin or the gateway is not reachable. Nothing was deleted."

ItemId = Annotated[str, Path(pattern=LIBRARY_ITEM_ID_PATTERN)]
ItemIdText = Annotated[str, StringConstraints(pattern=LIBRARY_ITEM_ID_PATTERN)]
_JSON = "application/json"


def _seasons(files: list[LibraryFile]) -> list[tuple[int, list[LibraryFile]]]:
    by_season: dict[int, list[LibraryFile]] = defaultdict(list)
    for file in files:
        if file.season is not None and file.episode is not None:
            by_season[file.season].append(file)
    return [(s, sorted(by_season[s], key=lambda f: f.episode or 0)) for s in sorted(by_season)]


def _detail_context(found: LibraryFilesResponse | None) -> dict[str, object]:
    if found is None:
        return {"title": None}
    # A show's files are listed by season; a movie's are its versions.
    versions = found.files if found.title.media_type is MediaType.MOVIE else []
    return {"title": found.title, "seasons": _seasons(found.files), "versions": versions}


@router.get(LIBRARY_PATH, response_class=HTMLResponse)
async def library_page(
    request: Request,
    query: Annotated[LibraryQuery, Query()],
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    response = await client.list_library()
    everything = response.titles if response is not None else []
    return render(
        request,
        "library.html",
        {
            "titles": query.apply(everything) if response is not None else None,
            "outdated_since": response and response.outdated_since,
            "query": query,
            "choices": choices_of(everything, query),
            "sort_labels": SORT_LABELS,
            "watched_labels": WATCHED_LABELS,
            "length_labels": LENGTH_LABELS,
            "status_labels": STATUS_LABELS,
        },
    )


@router.get(LIBRARY_POSTER_PATH)
async def poster(item_id: ItemId, client: OrchestratorClient = _CLIENT) -> Response:
    image = await client.library_poster(item_id)
    if image is None or image[1] not in POSTER_TYPES:
        return Response(status_code=status.HTTP_404_NOT_FOUND)
    return Response(image[0], media_type=image[1], headers=LIBRARY_POSTER_HEADERS)


@router.get(LIBRARY_DETAIL_PATH, response_class=HTMLResponse)
async def detail(
    request: Request, item_id: ItemId, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    return render(
        request,
        "partials/library_detail.html",
        {"item_id": item_id, **_detail_context(await client.library_files(item_id))},
    )


@router.post(DONE_WITH_PATH, response_class=HTMLResponse)
async def done_with(
    request: Request, item_id: ItemId, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    """Whoever may not delete tells the admins instead."""
    result = await client.done_with(item_id)
    if not isinstance(result, AttentionResult):
        detail = result.detail if isinstance(result, GatewayError) else _NO_ANSWER
        return failure_dialog(request, detail)
    return outcome_dialog(request, DONE_WITH_LABEL, message=result.text)


@router.post(LIBRARY_PLAN_PATH, response_class=HTMLResponse, dependencies=_ADMIN)
async def plan(
    request: Request,
    selection: Annotated[LibrarySelection, Form()],
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    found = await client.library_deletion_plan(selection)
    if found is None:
        return failure_dialog(request, _UNREACHABLE)
    if found.refused:
        return failure_dialog(request, found.refused, status.HTTP_200_OK, "Cannot delete this")
    return outcome_dialog(
        request,
        f"Delete {fmt.selection_name(found.title, found)}?",
        template="partials/library_plan.html",
        plan=found,
    )


@router.post(LIBRARY_PLANS_PATH, response_class=HTMLResponse, dependencies=_ADMIN)
async def plans(
    request: Request,
    item_id: Annotated[list[ItemIdText], Form(min_length=1, max_length=LIBRARY_PLANS_MAX)],
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    found = await client.library_deletion_plans(LibraryPlansRequest(item_ids=item_id))
    if found is None:
        return failure_dialog(request, _UNREACHABLE)
    can_go = [plan for plan in found.plans if not plan.refused]
    count = f"{len(can_go)} title{'' if len(can_go) == 1 else 's'}"
    return outcome_dialog(
        request,
        f"Delete {count}?" if can_go else "Nothing to delete",
        template="partials/library_bulk_plan.html",
        plans=can_go,
        refused=[plan for plan in found.plans if plan.refused],
        gone=len(set(item_id)) - len(found.plans),
    )


async def _what_is_left(client: OrchestratorClient, deleted: LibrarySelection) -> dict[str, Any]:
    """The row without what went, or its removal once nothing is left."""
    gone = {"removed_id": fmt.library_row_id(deleted.item_id)}
    if deleted.season is None and deleted.path is None:
        return gone
    left = await client.library_files(deleted.item_id)
    if left is None:
        return {}
    if not left.files:
        return gone
    return {"library_row": {**_detail_context(left), "open_season": deleted.season}}


@router.post(LIBRARY_DELETE_PATH, response_model=None, dependencies=_ADMIN)
async def delete(
    request: Request,
    payload: Annotated[LibraryDeleteRequest, Form()],
    client: OrchestratorClient = _CLIENT,
) -> Response:
    """A dialog, or JSON for the page that deletes several titles one by one."""
    result = await client.delete_from_library(payload)
    if request.headers.get("accept") == _JSON:
        if result is None:
            return JSONResponse({}, status.HTTP_502_BAD_GATEWAY)
        if isinstance(result, GatewayError):
            return JSONResponse({"error": result.detail}, result.status_code)
        return JSONResponse({"bytes_freed": result.bytes_freed})
    if result is None:
        return failure_dialog(
            request, "The gateway did not answer. Reload the page to see what is left."
        )
    if isinstance(result, GatewayError):
        return failure_dialog(request, result.detail)
    done = outcome_dialog(
        request,
        f"Deleted {fmt.selection_name(result.title, payload)}",
        message=f"{fmt.format_size(result.bytes_freed)} freed.",
        **await _what_is_left(client, payload),
    )
    # The button can also be on Coming Up, for a title somebody is done with.
    done.headers["HX-Trigger"] = COMING_UP_CHANGED_EVENT
    return done
