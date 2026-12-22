"""Title pages, person pages and the card's cast row. One gateway call each;
a credit or title opens the same detail card, so every page is a download
entry point."""

from collections import defaultdict
from math import ceil

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from medialab_contracts import (
    DEFAULT_CREDITS_PAGE_SIZE,
    PEOPLE_PAGE_SIZES,
    CreditKind,
    CreditSort,
    CrewMember,
    MediaType,
    PersonCredit,
    TitleDetail,
)

from medialab_web.auth import require_session
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    ALL_KIND_LABEL,
    CAST_PARTIAL_PATH,
    CAST_ROW_MAX,
    FIRST_PAGE,
    HX_HISTORY_RESTORE_HEADER,
    HX_REQUEST_HEADER,
    MOVIE_KIND_LABEL,
    NEWEST_SORT_LABEL,
    PERSON_PATH,
    POPULAR_SORT_LABEL,
    SHOW_KIND_LABEL,
    TITLE_PATH,
)
from medialab_web.deps import get_client
from medialab_web.rendering import render
from medialab_web.routes.search import search_timeout_seconds
from medialab_web.schemas.discover import CardItem

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_CREDITS_FRAGMENT = "partials/person_credits.html"
_ERROR_FRAGMENT = "partials/error.html"
_PERSON_UNAVAILABLE = "Could not load these titles. TMDB or the gateway is not reachable right now."
_OTHER_DEPARTMENT = "Other"

KIND_LABELS = {
    CreditKind.ALL: ALL_KIND_LABEL,
    CreditKind.MOVIE: MOVIE_KIND_LABEL,
    CreditKind.SHOW: SHOW_KIND_LABEL,
}
SORT_LABELS = {CreditSort.POPULAR: POPULAR_SORT_LABEL, CreditSort.NEWEST: NEWEST_SORT_LABEL}


def title_card(title: TitleDetail) -> CardItem:
    """The title as the card fields the download and watchlist partials expect."""
    return CardItem.model_validate(
        title.model_dump(
            include={
                "tmdb_id",
                "media_type",
                "title",
                "year",
                "overview",
                "vote_average",
                "poster_path",
                "on_watchlist",
                "watchlist_kind",
                "in_library",
            }
        )
    )


def credit_card(credit: PersonCredit) -> CardItem:
    return CardItem.model_validate(credit.model_dump(exclude={"popularity", "roles"}))


def crew_by_department(crew: list[CrewMember]) -> list[tuple[str, list[CrewMember]]]:
    grouped: dict[str, list[CrewMember]] = defaultdict(list)
    for member in crew:
        grouped[member.department or _OTHER_DEPARTMENT].append(member)
    return sorted(grouped.items())


def crew_by_job(crew: list[CrewMember]) -> list[tuple[str, list[CrewMember]]]:
    """Members sharing a job together, in the order the jobs first appear."""
    grouped: dict[str, list[CrewMember]] = defaultdict(list)
    for member in crew:
        grouped[member.job].append(member)
    return list(grouped.items())


@router.get(TITLE_PATH, response_class=HTMLResponse)
async def title_page(
    request: Request, media_type: MediaType, tmdb_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    title = await client.title_detail(media_type, tmdb_id)
    context: dict[str, object] = {"title": title}
    if title is not None:
        context |= {
            "item": title_card(title),
            "query": title.title,
            "cast_strip": title.cast[:CAST_ROW_MAX],
            "key_crew": crew_by_job(title.key_crew),
            "departments": crew_by_department(title.crew),
            "search_timeout": await search_timeout_seconds(client),
        }
    return render(request, "title.html", context)


@router.get(CAST_PARTIAL_PATH, response_class=HTMLResponse)
async def cast_row(
    request: Request, media_type: MediaType, tmdb_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    """The card's cast strip; empty when the title cannot be loaded, so the card
    still works."""
    title = await client.title_detail(media_type, tmdb_id)
    cast = title.cast[:CAST_ROW_MAX] if title else []
    return render(request, "partials/cast_row.html", {"cast": cast})


@router.get(PERSON_PATH, response_class=HTMLResponse)
async def person_page(
    request: Request,
    person_id: int,
    page: int = FIRST_PAGE,
    page_size: int = DEFAULT_CREDITS_PAGE_SIZE,
    sort: CreditSort = CreditSort.POPULAR,
    kind: CreditKind = CreditKind.ALL,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    if page_size not in PEOPLE_PAGE_SIZES:
        page_size = DEFAULT_CREDITS_PAGE_SIZE
    page = max(page, FIRST_PAGE)
    person = await client.person_page(
        person_id, page=page, page_size=page_size, sort=sort, kind=kind
    )
    context: dict[str, object] = {
        "person": person,
        "person_id": person_id,
        "cards": [(credit_card(c), c.roles) for c in person.credits] if person else [],
        "page_count": (
            max(ceil(person.total / max(person.page_size, FIRST_PAGE)), FIRST_PAGE) if person else 0
        ),
        "page_sizes": PEOPLE_PAGE_SIZES,
        "kind_labels": KIND_LABELS,
        "sort_labels": SORT_LABELS,
    }
    # A history restore re-requests the pushed URL with HX-Request set and
    # swaps the reply into the body, so it needs the full page.
    fragment = bool(request.headers.get(HX_REQUEST_HEADER)) and not request.headers.get(
        HX_HISTORY_RESTORE_HEADER
    )
    if fragment and person is None:
        response = render(request, _ERROR_FRAGMENT, {"message": _PERSON_UNAVAILABLE})
    else:
        response = render(request, _CREDITS_FRAGMENT if fragment else "person.html", context)
    response.headers["Vary"] = HX_REQUEST_HEADER
    return response
