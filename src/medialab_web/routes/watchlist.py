"""Following: the dates ahead, the shows and movies on the list, the picker
that starts one, its level, the controls of a card, and the episode view with Retry. Each
action is one gateway call (two to start a title that is not on the list)
rendered as a fragment."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from medialab_contracts import (
    FollowLevel,
    FollowRequest,
    MediaType,
    MovieFollowOptions,
    SeasonFollowMode,
    WatchlistItem,
    WatchlistKind,
)
from pydantic import ValidationError

from medialab_web.auth import require_session
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    ALL_KIND_LABEL,
    CHANGE_SAVED_NOT_SHOWN_MESSAGE,
    FOLLOW_BUTTON_PARTIAL_PATH,
    FOLLOW_LEVEL_PARTIAL_PATH,
    FOLLOW_NOW_PARTIAL_PATH,
    FOLLOW_PARTIAL_PATH,
    FOLLOWING_MESSAGES,
    FOLLOWING_PATH,
    FOLLOWING_TAB_LABELS,
    FOLLOWING_TITLE,
    HX_REFRESH_HEADER,
    LEGACY_WISHLIST_PATH,
    MEDIA_TYPE_LABELS,
    NOTHING_SUBMITTED_NOTICE,
    SEASON_DECISION_PARTIAL_PATH,
    START_ALL_PARTIAL_PATH,
    WATCHLIST_PARTIAL_PATH,
    WATCHLIST_PATH,
    WATCHLIST_SHOW_PARTIAL_PATH,
    FollowingTab,
)
from medialab_web.deps import get_client
from medialab_web.releases import buttons_for, by_nearness
from medialab_web.rendering import failure_dialog, outcome_dialog, render
from medialab_web.routes.search import search_timeout_seconds
from medialab_web.routes.shows import episode_list_context, picker_seasons
from medialab_web.schemas.discover import CardItem
from medialab_web.schemas.watchlist import FollowCard, FollowForm, FollowView, LevelForm

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_ERROR_FRAGMENT = "partials/error.html"
_NOTICE_FRAGMENT = "partials/notice.html"
_ACTIONS_FRAGMENT = "partials/watchlist_actions.html"
_PICKER_FRAGMENT = "partials/follow_picker.html"
_MOVIE_PICKER_FRAGMENT = "partials/movie_picker.html"
_FOLLOW_CARD_FRAGMENT = "partials/follow_card.html"
_EPISODE_LIST_FRAGMENT = "partials/episode_list.html"
_FOLLOW_ROUTE = WATCHLIST_PARTIAL_PATH + "/{media_type}/{tmdb_id}/follow"
_MOVIE_RETRY_ROUTE = WATCHLIST_PARTIAL_PATH + "/movie/{tmdb_id}/retry"
_NOT_STARTED = "Could not follow it."
_EPISODES_ROUTE = WATCHLIST_SHOW_PARTIAL_PATH + "/episodes"
_SUBMISSION_ROUTE = _EPISODES_ROUTE + "/{season}/{episode}/submission"
_MODE = Form(...)

CardQuery = Annotated[CardItem, Query()]
CardForm = Annotated[CardItem, Form()]
FollowCardQuery = Annotated[FollowCard, Query()]
FollowFormBody = Annotated[FollowForm, Form()]
LevelFormBody = Annotated[LevelForm, Form()]


def _error(request: Request, message: str) -> HTMLResponse:
    return render(
        request, _ERROR_FRAGMENT, {"message": message}, status_code=status.HTTP_502_BAD_GATEWAY
    )


async def _actions(request: Request, client: OrchestratorClient, item: CardItem) -> HTMLResponse:
    context: dict[str, object] = {"item": item, "swap_badge": True}
    if not item.following:
        context["buttons"] = await buttons_for(client, item)
    return render(request, _ACTIONS_FRAGMENT, context)


def _follow_card(request: Request, item: WatchlistItem) -> HTMLResponse:
    return render(request, _FOLLOW_CARD_FRAGMENT, {"item": item})


# --- page ---


@router.get(LEGACY_WISHLIST_PATH, include_in_schema=False)
@router.get(WATCHLIST_PATH, include_in_schema=False)
async def old_address(request: Request) -> RedirectResponse:
    query = f"?{request.url.query}" if request.url.query else ""
    return RedirectResponse(
        f"{FOLLOWING_PATH}{query}", status_code=status.HTTP_308_PERMANENT_REDIRECT
    )


@router.get(FOLLOWING_PATH, response_class=HTMLResponse)
async def following_page(
    request: Request,
    tab: FollowingTab | None = None,
    media_type: MediaType | None = None,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    """Upcoming opens first when anything has a date or is in cinemas."""
    if tab is None and media_type is not None:
        tab = FollowingTab.ALL
    if tab is not FollowingTab.ALL:
        upcoming = await client.upcoming()
        if tab is FollowingTab.UPCOMING or (
            upcoming and (upcoming.releases or upcoming.in_cinemas)
        ):
            return render(
                request,
                "upcoming.html",
                {
                    "tab": FollowingTab.UPCOMING,
                    "tabs": FOLLOWING_TAB_LABELS,
                    "upcoming": upcoming,
                    "groups": by_nearness(upcoming.releases) if upcoming else [],
                },
            )
    response = await client.list_watchlist(media_type=media_type)
    items = response.items if response else None
    return render(
        request,
        "watchlist.html",
        {
            "tab": FollowingTab.ALL,
            "tabs": FOLLOWING_TAB_LABELS,
            "media_type": media_type,
            "kinds": [*MEDIA_TYPE_LABELS.items(), (None, ALL_KIND_LABEL)],
            "items": items,
            "updates_only_movies": sum(1 for i in items or [] if i.movie and i.movie.paused),
            "search_timeout": await search_timeout_seconds(client),
        },
    )


# --- start and stop ---


@router.get(FOLLOW_PARTIAL_PATH, response_class=HTMLResponse)
async def follow_picker(
    request: Request, item: FollowCardQuery, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    context: dict[str, object] = {"item": item.card, "view": item.view.value}
    if item.media_type is MediaType.MOVIE:
        options: MovieFollowOptions | None = MovieFollowOptions()
        if item.following:
            # Defaults here would be saved over the movie's own options.
            options = await _listed_movie(client, item.tmdb_id)
        if options is None:
            return failure_dialog(request, "Could not load the options of this movie.")
        return render(request, _MOVIE_PICKER_FRAGMENT, {**context, "options": options})
    show = await client.browse_show(item.tmdb_id)
    if show is None:
        return failure_dialog(
            request, "Could not load the seasons. TMDB or the gateway is not reachable."
        )
    groups = await client.episode_groups(item.tmdb_id)
    return render(
        request,
        _PICKER_FRAGMENT,
        {
            **context,
            "seasons": picker_seasons(show),
            "episode_groups": groups.groups if groups is not None else [],
            "auto_group_id": groups.auto_group_id if groups is not None else None,
        },
    )


async def _listed_movie(client: OrchestratorClient, tmdb_id: int) -> MovieFollowOptions | None:
    listed = await client.list_watchlist(media_type=MediaType.MOVIE)
    return next((i.movie for i in listed.items if i.tmdb_id == tmdb_id), None) if listed else None


@router.get(FOLLOW_BUTTON_PARTIAL_PATH, response_class=HTMLResponse)
async def follow_cancel(
    request: Request, item: FollowCardQuery, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    return await _actions(request, client, item.card)


async def _start(
    client: OrchestratorClient, form: FollowForm, show_options: FollowRequest | None
) -> WatchlistItem | None:
    """Follow the title, on the list or not. One that could not be followed is
    not left on it."""
    item = form.card
    is_new = False
    if not item.on_watchlist:
        added = await client.add_to_watchlist(
            item.media_type, item.tmdb_id, item.watchlist_request()
        )
        if added is None:
            return None
        # The page may be old: a title that was started since stays.
        is_new = added.kind is WatchlistKind.SAVED
    if show_options is None:
        followed = await client.follow_movie(item.tmdb_id, form.movie_request())
    else:
        followed = await client.follow_show(item.tmdb_id, show_options)
    if followed is None and is_new:
        await client.remove_from_watchlist(item.media_type, item.tmdb_id)
    return followed


@router.put(FOLLOW_PARTIAL_PATH, response_class=HTMLResponse)
async def follow(
    request: Request, form: FollowFormBody, client: OrchestratorClient = _CLIENT
) -> Response:
    item = form.card
    is_movie = item.media_type is MediaType.MOVIE
    try:
        show_options = None if is_movie else form.follow_request()
    except ValidationError:
        return failure_dialog(
            request, "Pick a season and an episode.", status.HTTP_422_UNPROCESSABLE_CONTENT
        )
    followed = await _start(client, form, show_options)
    if followed is None:
        return failure_dialog(request, _NOT_STARTED)
    if form.view is FollowView.CARD:
        return _follow_card(request, followed)
    return await _actions(request, client, item.as_listed(followed))


@router.post(FOLLOW_NOW_PARTIAL_PATH, response_class=HTMLResponse)
async def follow_now(
    request: Request, item: CardForm, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    """Follow with the usual options and download automatically, from an offer
    elsewhere on the page. The title's own buttons change along."""
    if item.following:
        followed = await client.resume_follow(item.media_type, item.tmdb_id)
    else:
        form = FollowForm(**item.model_dump(), level=FollowLevel.DOWNLOAD)
        options = None if item.media_type is MediaType.MOVIE else form.follow_request()
        followed = await _start(client, form, options)
    if followed is None:
        return failure_dialog(request, _NOT_STARTED)
    return outcome_dialog(
        request,
        FOLLOWING_TITLE.format(title=item.title),
        message=FOLLOWING_MESSAGES[item.media_type],
        followed_item=item.as_listed(followed),
        followed_card=followed,
    )


@router.post(FOLLOW_LEVEL_PARTIAL_PATH, response_class=HTMLResponse)
async def change_level(
    request: Request, form: LevelFormBody, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    change = client.resume_follow if form.level is FollowLevel.DOWNLOAD else client.pause_follow
    changed = await change(form.media_type, form.tmdb_id)
    if changed is None:
        return failure_dialog(request, "Could not change it.")
    if form.view is FollowView.CARD:
        return _follow_card(request, changed)
    return await _actions(request, client, form.card.as_listed(changed))


@router.delete(WATCHLIST_PARTIAL_PATH, response_class=HTMLResponse)
async def stop(
    request: Request, item: CardQuery, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    if not await client.remove_from_watchlist(item.media_type, item.tmdb_id):
        return failure_dialog(request, "Could not stop following it.")
    return await _actions(request, client, item.as_listed(None))


@router.post(START_ALL_PARTIAL_PATH, response_class=HTMLResponse)
async def start_all(request: Request, client: OrchestratorClient = _CLIENT) -> Response:
    if await client.start_all_movies() is None:
        return failure_dialog(request, "Could not start the movies.")
    return Response(status_code=status.HTTP_200_OK, headers={HX_REFRESH_HEADER: "true"})


@router.post(_MOVIE_RETRY_ROUTE, response_class=HTMLResponse)
async def retry_movie(
    request: Request, tmdb_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    item = await client.retry_movie(tmdb_id)
    if item is None:
        return failure_dialog(request, "Could not retry it.")
    return _follow_card(request, item)


@router.post(_FOLLOW_ROUTE + "/check", response_class=HTMLResponse)
async def check(
    request: Request, media_type: MediaType, tmdb_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    result = await client.check_follow(media_type, tmdb_id)
    if result is None:
        return failure_dialog(request, "The check failed at the gateway.")
    message = (
        f"Started {', '.join(result.submitted)}." if result.submitted else NOTHING_SUBMITTED_NOTICE
    )
    return render(request, _NOTICE_FRAGMENT, {"message": message})


# --- episodes ---


async def _episode_list(
    request: Request, client: OrchestratorClient, tmdb_id: int, *, changed: bool = False
) -> HTMLResponse:
    """The list again; after a change that cannot be re-read, the old list stays."""
    show = await client.watchlist_episodes(tmdb_id)
    if show is None and changed:
        return failure_dialog(request, CHANGE_SAVED_NOT_SHOWN_MESSAGE)
    if show is None:
        return _error(request, "Could not load the episodes. TMDB or the gateway is not reachable.")
    return render(request, _EPISODE_LIST_FRAGMENT, episode_list_context(show))


@router.get(_EPISODES_ROUTE, response_class=HTMLResponse)
async def episodes(
    request: Request, tmdb_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    return await _episode_list(request, client, tmdb_id)


@router.post(SEASON_DECISION_PARTIAL_PATH, response_class=HTMLResponse)
async def decide_season(
    request: Request,
    tmdb_id: int,
    season: int,
    mode: SeasonFollowMode = _MODE,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    """How a season whose pack was not found continues; the episode list is
    re-rendered so the season shows its new state."""
    if await client.decide_season(tmdb_id, season, mode) is None:
        return failure_dialog(request, "Could not record the choice for that season.")
    return await _episode_list(request, client, tmdb_id, changed=True)


@router.delete(_SUBMISSION_ROUTE, response_class=HTMLResponse)
async def retry(
    request: Request,
    tmdb_id: int,
    season: int,
    episode: int,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    if not await client.retry_episode(tmdb_id, season, episode):
        return failure_dialog(request, "Could not clear the submission.")
    return await _episode_list(request, client, tmdb_id, changed=True)
