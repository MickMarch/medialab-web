"""Discover grid and title detail. Each handler is at most one gateway call
per panel; every fragment carries the card's fields forward as hx-vals, so
the server keeps no state."""

from asyncio import gather
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from medialab_contracts import DiscoverList, DiscoverResponse, Genre, MediaType
from pydantic import BeforeValidator

from medialab_web.auth import require_session, visitor_of
from medialab_web.client import OrchestratorClient
from medialab_web.constants import DISCOVER_PATH, FIRST_PAGE, KIDS_SHOWS_GENRE
from medialab_web.deps import get_client
from medialab_web.rendering import render
from medialab_web.routes.search import search_timeout_seconds
from medialab_web.schemas.discover import CardItem
from medialab_web.title_actions import actions_for

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_ITEMS_FRAGMENT = "partials/discover_items.html"

# The select holds genres by id and the other lists by name; "" is trending,
# as an old address has it.
Choice = Annotated[
    int | DiscoverList, BeforeValidator(lambda value: value or DiscoverList.TRENDING)
]
CardQuery = Annotated[CardItem, Query()]


class DetailRequest(CardItem):
    """A card's fields plus the text typed on the Search page, if any. The
    query rides along to the torrent search as the alternate query; Discover
    sends none and the title stands in."""

    query: str = ""

    def card(self) -> CardItem:
        return CardItem.model_validate(self.model_dump(exclude={"query"}))


DetailQuery = Annotated[DetailRequest, Query()]


async def _titles(
    client: OrchestratorClient, media_type: MediaType, choice: int | DiscoverList, page: int
) -> DiscoverResponse | None:
    if choice is DiscoverList.TRENDING:
        return await client.discover(media_type, page=page)
    if isinstance(choice, DiscoverList):
        return await client.discover(media_type, page=page, listing=choice)
    return await client.discover(media_type, page=page, genre=choice)


def _not_listed(genres: list[Genre], offered: list[DiscoverList]) -> list[Genre]:
    """Without the genre that is there as the Kids list."""
    if DiscoverList.KIDS not in offered:
        return genres
    return [genre for genre in genres if genre.id != KIDS_SHOWS_GENRE]


def _items_context(
    response: DiscoverResponse | None, media_type: MediaType, genre: int | DiscoverList
) -> dict[str, object]:
    cards = (
        [CardItem.model_validate(item.model_dump()) for item in response.items] if response else []
    )
    return {"discover": response, "cards": cards, "media_type": media_type, "genre": genre}


@router.get(DISCOVER_PATH, response_class=HTMLResponse)
async def discover_page(
    request: Request,
    media_type: MediaType = MediaType.MOVIE,
    genre: Choice = DiscoverList.TRENDING,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    genres = await client.discover_genres(media_type)
    offered = genres.lists if genres else [DiscoverList.TRENDING]
    if genre == KIDS_SHOWS_GENRE and DiscoverList.KIDS in offered:
        genre = DiscoverList.KIDS
    # Movies have seasons that shows do not, and an old address may be out of
    # season. When the genres could not be read, the list may still answer.
    if isinstance(genre, DiscoverList) and genre not in offered:
        if genres is None:
            offered = [*offered, genre]
        else:
            genre = DiscoverList.TRENDING
    response = await _titles(client, media_type, genre, FIRST_PAGE)
    return render(
        request,
        "discover.html",
        {
            **_items_context(response, media_type, genre),
            "lists": offered,
            "genres": _not_listed(genres.genres if genres else [], offered),
            "media_types": list(MediaType),
            "kept_list": genre if genre in offered[1:] else None,
        },
    )


@router.get("/partials/discover", response_class=HTMLResponse)
async def discover_items(
    request: Request,
    media_type: MediaType,
    genre: Choice = DiscoverList.TRENDING,
    page: int = FIRST_PAGE,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    # A friendly message rather than an error status so HTMX swaps it in.
    response = await _titles(client, media_type, genre, page)
    return render(request, _ITEMS_FRAGMENT, _items_context(response, media_type, genre))


@router.get("/partials/discover/detail", response_class=HTMLResponse)
async def detail(
    request: Request, detail: DetailQuery, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    item = detail.card()
    actions, search_timeout = await gather(
        actions_for(client, item, visitor_of(request)), search_timeout_seconds(client)
    )
    return render(
        request,
        "partials/discover_detail.html",
        {
            "item": item,
            "actions": actions,
            "query": detail.query,
            "search_timeout": search_timeout,
        },
    )
