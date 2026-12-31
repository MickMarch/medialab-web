"""What adds a title, the choices about one that is on the list, and Retry of an
episode. Each answer is a fragment."""

from asyncio import gather
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse, Response
from medialab_contracts import (
    FollowLevel,
    FollowOptions,
    FollowRequest,
    FollowStartMode,
    MediaType,
    SeasonFollowMode,
)

from medialab_web.adding import follow_as_usual, follow_title
from medialab_web.auth import AdminRequired, require_admin, require_session, visitor_of
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    ADD_SHOW_PARTIAL_PATH,
    CHANGE_SAVED_NOT_SHOWN_MESSAGE,
    ENDED_SHOW_STATUSES,
    FOLLOW_BUTTON_PARTIAL_PATH,
    FOLLOW_LEVEL_PARTIAL_PATH,
    FOLLOW_NOW_PARTIAL_PATH,
    FOLLOW_PARTIAL_PATH,
    HX_REFRESH_HEADER,
    KEEP_ADDING_PARTIAL_PATH,
    NO_SEASON_CHOSEN_MESSAGE,
    NOTHING_SUBMITTED_NOTICE,
    SEASON_DECISION_PARTIAL_PATH,
    START_ALL_PARTIAL_PATH,
    WATCHLIST_PARTIAL_PATH,
    WATCHLIST_SHOW_PARTIAL_PATH,
    ShowPart,
)
from medialab_web.deps import get_client
from medialab_web.rendering import failure_dialog, render
from medialab_web.routes.search import NOT_ADDED_MESSAGE, added_dialog
from medialab_web.routes.shows import episode_list_context, season_choices
from medialab_web.schemas.discover import CardItem
from medialab_web.schemas.watchlist import (
    AddShowForm,
    ChosenParts,
    KeepAddingForm,
    LevelForm,
    MovieOptionsForm,
)
from medialab_web.title_actions import actions_for, as_listed_now

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_ADMIN = [Depends(require_admin)]
_NOTICE_FRAGMENT = "partials/notice.html"
_ACTIONS_FRAGMENT = "partials/title_actions.html"
_ADD_SHOW_FRAGMENT = "partials/add_show.html"
_MOVIE_PICKER_FRAGMENT = "partials/movie_picker.html"
_EPISODE_LIST_FRAGMENT = "partials/episode_list.html"
_FOLLOW_ROUTE = WATCHLIST_PARTIAL_PATH + "/{media_type}/{tmdb_id}/follow"
_MOVIE_RETRY_ROUTE = WATCHLIST_PARTIAL_PATH + "/movie/{tmdb_id}/retry"
_NOT_CHANGED = "Could not change it."
_EPISODES_ROUTE = WATCHLIST_SHOW_PARTIAL_PATH + "/episodes"
_SUBMISSION_ROUTE = _EPISODES_ROUTE + "/{season}/{episode}/submission"
_MODE = Form(...)

CardQuery = Annotated[CardItem, Query()]
MovieOptionsBody = Annotated[MovieOptionsForm, Form()]
AddShowBody = Annotated[AddShowForm, Form()]
KeepAddingBody = Annotated[KeepAddingForm, Form()]
LevelFormBody = Annotated[LevelForm, Form()]


async def _actions(request: Request, client: OrchestratorClient, item: CardItem) -> HTMLResponse:
    context = {"item": item, "actions": await actions_for(client, item, visitor_of(request))}
    return render(request, _ACTIONS_FRAGMENT, context)


# --- add, change and stop ---


@router.get(FOLLOW_PARTIAL_PATH, response_class=HTMLResponse, dependencies=_ADMIN)
async def movie_options(
    request: Request, item: CardQuery, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    now = await as_listed_now(client, item)
    listed = now[1] if now else None
    if listed is None or listed.movie is None:
        # Defaults here would be saved over the movie's own options.
        return failure_dialog(request, "Could not load the options of this movie.")
    return render(request, _MOVIE_PICKER_FRAGMENT, {"item": item, "options": listed.movie})


@router.put(FOLLOW_PARTIAL_PATH, response_class=HTMLResponse, dependencies=_ADMIN)
async def save_movie_options(
    request: Request, form: MovieOptionsBody, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    followed = await follow_title(client, form.card, form.request())
    if followed is None:
        return failure_dialog(request, _NOT_CHANGED)
    return await _actions(request, client, form.card.as_listed(followed))


@router.get(ADD_SHOW_PARTIAL_PATH, response_class=HTMLResponse)
async def add_show_form(
    request: Request, item: CardQuery, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    """The form, filled in with what was chosen when the show is being added already."""
    show, groups, now = await gather(
        client.browse_show(item.tmdb_id),
        client.episode_groups(item.tmdb_id),
        as_listed_now(client, item),
    )
    if show is None:
        return failure_dialog(
            request, "Could not load the seasons. TMDB or the gateway is not reachable."
        )
    if now is None:
        # An empty form would be saved over what was chosen.
        return failure_dialog(request, "Could not load what is added of this show.")
    return render(
        request,
        _ADD_SHOW_FRAGMENT,
        {
            "item": item,
            "seasons": season_choices(show),
            "is_running": show.status not in ENDED_SHOW_STATUSES,
            "episode_groups": groups.groups if groups is not None else [],
            "auto_group_id": groups.auto_group_id if groups is not None else None,
            "chosen": ChosenParts.of(now[1]),
        },
    )


@router.post(ADD_SHOW_PARTIAL_PATH, response_class=HTMLResponse)
async def add_show(
    request: Request, form: AddShowBody, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    if form.part is ShowPart.SEASONS and not form.seasons:
        return failure_dialog(
            request, NO_SEASON_CHOSEN_MESSAGE, status.HTTP_422_UNPROCESSABLE_CONTENT
        )
    followed = await follow_title(client, form.card, form.request())
    if followed is None:
        return failure_dialog(request, NOT_ADDED_MESSAGE)
    return await _actions(request, client, form.card.as_listed(followed))


@router.get(FOLLOW_BUTTON_PARTIAL_PATH, response_class=HTMLResponse)
async def cancel(
    request: Request, item: CardQuery, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    return await _actions(request, client, item)


@router.post(KEEP_ADDING_PARTIAL_PATH, response_class=HTMLResponse)
async def keep_adding(
    request: Request, form: KeepAddingBody, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    """The switch of a show. Off keeps what was chosen besides new episodes
    coming; a show that has nothing else chosen leaves the list. What the list
    holds decides, since the page may be old."""
    now = await as_listed_now(client, form.card)
    if now is None:
        return failure_dialog(request, _NOT_CHANGED)
    item, listed = now
    follow = listed.follow if listed else None
    if not form.on and item.followed_level is not FollowLevel.DOWNLOAD:
        return await _actions(request, client, item)
    if not form.on and follow and follow.start.mode is FollowStartMode.NEW_ONLY:
        return await stop(request, item, client)
    if follow is None:
        followed = await follow_as_usual(
            client, item, FollowLevel.DOWNLOAD, is_admin=visitor_of(request).is_admin
        )
    else:
        options = follow.model_dump(include=set(FollowOptions.model_fields))
        wanted = FollowRequest.model_validate({**options, "new_episodes": form.on})
        if follow.paused:
            wanted.level = FollowLevel.DOWNLOAD
        followed = await client.follow_show(item.tmdb_id, wanted)
    if followed is None:
        return failure_dialog(request, _NOT_CHANGED)
    return await _actions(request, client, item.as_listed(followed))


@router.post(FOLLOW_NOW_PARTIAL_PATH, response_class=HTMLResponse)
async def follow_now(
    request: Request, form: LevelFormBody, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    """Put the title on the list with the usual options, to be added when it can
    be or only for news. The title's own buttons change along."""
    item = form.card
    is_admin = visitor_of(request).is_admin
    if form.level is FollowLevel.UPDATES and not is_admin:
        raise AdminRequired()
    followed = await follow_as_usual(client, item, form.level, is_admin=is_admin)
    if followed is None:
        return failure_dialog(request, NOT_ADDED_MESSAGE)
    return await added_dialog(request, client, item, followed, form.level)


@router.post(FOLLOW_LEVEL_PARTIAL_PATH, response_class=HTMLResponse, dependencies=_ADMIN)
async def change_level(
    request: Request, form: LevelFormBody, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    change = client.resume_follow if form.level is FollowLevel.DOWNLOAD else client.pause_follow
    changed = await change(form.media_type, form.tmdb_id)
    if changed is None:
        return failure_dialog(request, _NOT_CHANGED)
    return await _actions(request, client, form.card.as_listed(changed))


@router.delete(WATCHLIST_PARTIAL_PATH, response_class=HTMLResponse)
async def stop(
    request: Request, item: CardQuery, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    if not await client.remove_from_watchlist(item.media_type, item.tmdb_id):
        return failure_dialog(request, _NOT_CHANGED)
    return await _actions(request, client, item.as_listed(None))


@router.post(START_ALL_PARTIAL_PATH, response_class=HTMLResponse, dependencies=_ADMIN)
async def start_all(request: Request, client: OrchestratorClient = _CLIENT) -> Response:
    if await client.start_all_movies() is None:
        return failure_dialog(request, "Could not start the movies.")
    return Response(status_code=status.HTTP_200_OK, headers={HX_REFRESH_HEADER: "true"})


@router.post(_MOVIE_RETRY_ROUTE, response_class=HTMLResponse)
async def retry_movie(
    request: Request, tmdb_id: int, form: LevelFormBody, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    item = await client.retry_movie(tmdb_id)
    if item is None:
        return failure_dialog(request, "Could not retry it.")
    return await _actions(request, client, form.card.as_listed(item))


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


async def _episode_list(request: Request, client: OrchestratorClient, tmdb_id: int) -> HTMLResponse:
    """The list again after a change; when it cannot be re-read, the old one stays."""
    show = await client.watchlist_episodes(tmdb_id)
    if show is None:
        return failure_dialog(request, CHANGE_SAVED_NOT_SHOWN_MESSAGE)
    return render(request, _EPISODE_LIST_FRAGMENT, episode_list_context(show))


@router.post(SEASON_DECISION_PARTIAL_PATH, response_class=HTMLResponse, dependencies=_ADMIN)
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
    return await _episode_list(request, client, tmdb_id)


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
    return await _episode_list(request, client, tmdb_id)
