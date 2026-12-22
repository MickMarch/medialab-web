"""The library page: every title in Jellyfin, what is behind each, and
deleting a title, a season or an episode after showing every file."""

from collections import defaultdict
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, Path, Request, status
from fastapi.responses import HTMLResponse, Response
from medialab_contracts import (
    LIBRARY_ITEM_ID_PATTERN,
    LibraryDeleteRequest,
    LibraryFile,
    LibraryFilesResponse,
    LibrarySelection,
    LibraryTitle,
    MediaType,
)

from medialab_web import format as fmt
from medialab_web.auth import require_session
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    LIBRARY_DELETE_PATH,
    LIBRARY_DETAIL_PATH,
    LIBRARY_PATH,
    LIBRARY_PLAN_PATH,
    LIBRARY_POSTER_HEADERS,
    LIBRARY_POSTER_PATH,
    POSTER_TYPES,
    LibrarySort,
)
from medialab_web.deps import get_client
from medialab_web.rendering import failure_dialog, outcome_dialog, render
from medialab_web.schemas.errors import GatewayError

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_UNREACHABLE = "Jellyfin or the gateway is not reachable. Nothing was deleted."

ItemId = Annotated[str, Path(pattern=LIBRARY_ITEM_ID_PATTERN)]


def _sorted(titles: list[LibraryTitle], sort: LibrarySort) -> list[LibraryTitle]:
    if sort is LibrarySort.LARGEST:
        return sorted(titles, key=lambda t: t.size_bytes, reverse=True)
    if sort is LibrarySort.NEWEST:
        return sorted(
            titles, key=lambda t: t.added_at.timestamp() if t.added_at else 0, reverse=True
        )
    return sorted(titles, key=lambda t: fmt.sort_title(t.title))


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
    media_type: MediaType | None = None,
    sort: LibrarySort = LibrarySort.TITLE,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    response = await client.list_library()
    titles = None
    if response is not None:
        chosen = [t for t in response.titles if media_type in (None, t.media_type)]
        titles = _sorted(chosen, sort)
    return render(
        request, "library.html", {"titles": titles, "media_type": media_type, "sort": sort}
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


@router.post(LIBRARY_PLAN_PATH, response_class=HTMLResponse)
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


@router.post(LIBRARY_DELETE_PATH, response_class=HTMLResponse)
async def delete(
    request: Request,
    payload: Annotated[LibraryDeleteRequest, Form()],
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    result = await client.delete_from_library(payload)
    if result is None:
        return failure_dialog(
            request, "The gateway did not answer. Reload the page to see what is left."
        )
    if isinstance(result, GatewayError):
        return failure_dialog(request, result.detail)
    return outcome_dialog(
        request,
        f"Deleted {fmt.selection_name(result.title, payload)}",
        message=f"{fmt.format_size(result.bytes_freed)} freed.",
        **await _what_is_left(client, payload),
    )
