"""Search -> pick a title -> (show scope) -> torrent table -> Download.
Each step is one gateway call rendered as a fragment; no state on the server:
every fragment carries what the next one needs as query or form fields."""

from typing import Any

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse
from medialab_contracts import (
    SUGGEST_QUERY_MAX_LENGTH,
    SUGGEST_QUERY_MIN_LENGTH,
    BestDownloadRequest,
    BestDownloadResult,
    ExistingCopy,
    FollowLevel,
    MediaType,
    SearchProgressState,
    SuggestKind,
    WatchlistItem,
)

from medialab_web.adding import follow_as_usual
from medialab_web.auth import require_admin, require_session, visitor_of
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    ADDED_MESSAGES,
    ADDED_TITLE,
    BEST_DOWNLOAD_PATH,
    COPY_IN_LIBRARY_CODE,
    COPY_IN_LIBRARY_TITLE,
    DEFAULT_SEARCH_TIMEOUT_SECONDS,
    DOWNLOAD_FAILED_MESSAGE,
    DOWNLOAD_FAILED_TITLE,
    DOWNLOAD_STARTED_TITLE,
    DOWNLOADER_SERVICE_NAME,
    DOWNLOADS_PATH,
    FIRST_PAGE,
    HTTP_PREFIX,
    LIVE_FILL_CLASS,
    LOWER_RESOLUTION_TITLE,
    MAGNET_PREFIX,
    MIN_TARGETABLE_SEASON,
    NOTHING_FOUND_MESSAGE,
    NOTHING_FOUND_TITLE,
    PERCENT_MAX,
    POSTED_MESSAGE,
    POSTED_TITLE,
    REDO_NOTICE,
    SEARCH_MODE_COOKIE,
    SEARCH_MODE_LABELS,
    SEARCH_MODE_MEDIA_TYPES,
    SEARCH_PARTIAL_PATH,
    SEARCH_PATH,
    SEARCH_PROGRESS_PARTIAL_PATH,
    SEARCH_TIMEOUT_SETTING,
    SHOWN_ERROR_CODES,
    SUGGEST_PARTIAL_PATH,
    SUGGEST_PAUSE_MS,
    TITLE_PATH,
    TMDB_RESULTS_MAX,
    WAITS_FOR_ADMIN_LABEL,
    WAITS_FOR_ADMIN_MESSAGE,
    WAITS_FOR_ADMIN_TITLE,
    WHOLE_SERIES,
    WHOLE_SERIES_MESSAGE,
    SearchMode,
)
from medialab_web.deps import get_client
from medialab_web.media import from_tmdb_media_type
from medialab_web.rendering import failure_dialog, outcome_dialog, render
from medialab_web.schemas.discover import CardItem
from medialab_web.schemas.downloads import DownloadResponse
from medialab_web.schemas.errors import GatewayError
from medialab_web.schemas.torrents import TorrentResult
from medialab_web.title_actions import JUST_ADDED, TitleActions, actions_for

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_ADMIN = [Depends(require_admin)]
_SEASONS_KEY = "seasons"
_SEASON_NUMBER_KEY = "season_number"
_EPISODE_COUNT_KEY = "episode_count"
_ERROR_FRAGMENT = "partials/error.html"
NOT_ADDED_MESSAGE = "It could not be added."


def _error(request: Request, message: str) -> HTMLResponse:
    return render(
        request, _ERROR_FRAGMENT, {"message": message}, status_code=status.HTTP_502_BAD_GATEWAY
    )


def failure_message(result: GatewayError | None, generic: str) -> str:
    """The gateway's own detail for a refusal it explains, ``generic`` otherwise."""
    if isinstance(result, GatewayError) and result.code in SHOWN_ERROR_CODES:
        return result.detail
    return generic


async def search_timeout_seconds(client: OrchestratorClient) -> int:
    """The downloader's configured search timeout, so the searching bar runs
    for the real ceiling; the default when the gateway is unreachable."""
    suite = await client.as_service().get_settings()
    if suite is None:
        return DEFAULT_SEARCH_TIMEOUT_SECONDS
    for setting in suite.services.get(DOWNLOADER_SERVICE_NAME, []):
        if setting.key == SEARCH_TIMEOUT_SETTING and isinstance(setting.value, int):
            return setting.value
    return DEFAULT_SEARCH_TIMEOUT_SECONDS


def _remembered_mode(request: Request, mode: SearchMode | None) -> SearchMode:
    if mode is not None:
        return mode
    try:
        return SearchMode(request.cookies.get(SEARCH_MODE_COOKIE, SearchMode.TITLES))
    except ValueError:
        return SearchMode.TITLES


def _remember(response: HTMLResponse, mode: SearchMode) -> HTMLResponse:
    """Keep the choice for the next visit to the Search page."""
    response.set_cookie(SEARCH_MODE_COOKIE, mode.value, httponly=True, samesite="lax")
    return response


@router.get(SEARCH_PATH, response_class=HTMLResponse)
async def search_page(
    request: Request, query: str | None = None, mode: SearchMode | None = None
) -> HTMLResponse:
    return render(
        request,
        "search.html",
        {
            "query": query or "",
            "mode": _remembered_mode(request, mode),
            "search_modes": SEARCH_MODE_LABELS,
            "suggest_path": SUGGEST_PARTIAL_PATH,
            "suggest_pause_ms": SUGGEST_PAUSE_MS,
            "suggest_min_length": SUGGEST_QUERY_MIN_LENGTH,
            "search_partial_path": SEARCH_PARTIAL_PATH,
        },
    )


@router.get(SEARCH_PARTIAL_PATH, response_class=HTMLResponse)
async def search_results(
    request: Request,
    query: str,
    mode: SearchMode = SearchMode.TITLES,
    page: int = FIRST_PAGE,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    """Titles, one kind of title, or people for the search bar; the mode is remembered for the
    next visit to the Search page."""
    if mode is SearchMode.PEOPLE:
        response = await people_results(request, query, max(page, FIRST_PAGE), client)
    else:
        response = await tmdb_results(request, query, SEARCH_MODE_MEDIA_TYPES.get(mode), client)
    return _remember(response, mode)


@router.get(SUGGEST_PARTIAL_PATH, response_class=HTMLResponse)
async def suggestions(
    request: Request,
    query: str = "",
    mode: SearchMode = SearchMode.TITLES,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    """Names for a half-typed text; nothing when it is short or the gateway fails."""
    text = query.strip()
    found = None
    if SUGGEST_QUERY_MIN_LENGTH <= len(text) <= SUGGEST_QUERY_MAX_LENGTH:
        found = await client.suggest(text, SuggestKind(mode.value))
    names = found.suggestions if found else []
    return _remember(render(request, "partials/suggestions.html", {"suggestions": names}), mode)


async def people_results(
    request: Request, query: str, page: int, client: OrchestratorClient
) -> HTMLResponse:
    response = await client.search_people(query, page)
    if response is None:
        return _error(request, "People search failed at the gateway.")
    return render(
        request,
        "partials/people_results.html",
        {"people": response, "query": query, "search_partial_path": SEARCH_PARTIAL_PATH},
    )


@router.get("/partials/search/tmdb", response_class=HTMLResponse)
async def tmdb_results(
    request: Request,
    query: str,
    media_type: MediaType | None = None,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    """Movies and shows matching ``query``, or only ``media_type`` when set."""
    response = await client.search_tmdb(query)
    if response is None:
        return _error(request, "TMDB search failed at the gateway.")
    wanted = {media_type} if media_type else set(MediaType)
    results = [
        CardItem.from_search(r)
        for r in response.data
        if from_tmdb_media_type(r.media_type) in wanted
    ]
    return render(
        request,
        "partials/tmdb_results.html",
        {"results": results[:TMDB_RESULTS_MAX], "query": query, "media_type": media_type},
    )


@router.get("/partials/search/scope", response_class=HTMLResponse, dependencies=_ADMIN)
async def show_scope(
    request: Request,
    tmdb_id: int,
    title: str,
    year: str,
    query: str = "",
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    detail = await client.search_tmdb_show(tmdb_id)
    raw: list[dict[str, Any]] = (detail.data or {}).get(_SEASONS_KEY, []) if detail else []
    # Season 0 is Specials; not targetable by an S0N tag, so it is dropped.
    seasons = [
        {
            "number": int(s.get(_SEASON_NUMBER_KEY, 0)),
            "episodes": int(s.get(_EPISODE_COUNT_KEY, 0)),
        }
        for s in raw
        if int(s.get(_SEASON_NUMBER_KEY, 0)) >= MIN_TARGETABLE_SEASON
    ]
    return render(
        request,
        "partials/scope.html",
        {
            "tmdb_id": tmdb_id,
            "title": title,
            "year": year,
            "seasons": seasons,
            "query": query,
        },
    )


async def _title_card(
    client: OrchestratorClient, media_type: MediaType, tmdb_id: int, title: str, year: str
) -> CardItem:
    """The title as the gateway knows it now, or from the fields at hand."""
    detail = await client.title_detail(media_type, tmdb_id)
    if detail is not None:
        return CardItem.from_title(detail)
    return CardItem(media_type=media_type, tmdb_id=tmdb_id, title=title, year=year)


async def _follow_when_out(
    client: OrchestratorClient, media_type: MediaType, tmdb_id: int, title: str, year: str
) -> CardItem | None:
    """The movie to offer for later, after a search found nothing."""
    if media_type is not MediaType.MOVIE:
        return None
    item = await _title_card(client, media_type, tmdb_id, title, year)
    return None if item.in_library or item.followed_level is FollowLevel.DOWNLOAD else item


async def added_dialog(
    request: Request,
    client: OrchestratorClient,
    item: CardItem,
    followed: WatchlistItem,
    level: FollowLevel,
) -> HTMLResponse:
    """Says what happens now, and draws the title's buttons again."""
    is_added = level is FollowLevel.DOWNLOAD
    changed = item.as_listed(followed)
    return outcome_dialog(
        request,
        (ADDED_TITLE if is_added else POSTED_TITLE).format(title=item.title),
        message=ADDED_MESSAGES[item.media_type] if is_added else POSTED_MESSAGE,
        changed_item=changed,
        actions=await actions_for(client, changed, visitor_of(request)),
    )


async def _add_when_out(
    request: Request, client: OrchestratorClient, tmdb_id: int, title: str, year: str
) -> HTMLResponse:
    """A movie that turned out not to be out yet: it is added once it is."""
    item = await _title_card(client, MediaType.MOVIE, tmdb_id, title, year)
    followed = await follow_as_usual(
        client, item, FollowLevel.DOWNLOAD, is_admin=visitor_of(request).is_admin
    )
    if followed is None:
        return failure_dialog(request, NOT_ADDED_MESSAGE)
    return await added_dialog(request, client, item, followed, FollowLevel.DOWNLOAD)


def _started(request: Request, media_type: MediaType, tmdb_id: int, name: str) -> HTMLResponse:
    """The dialog of a started download. A movie's button turns into its state;
    a show can have more to add."""
    item = CardItem(media_type=media_type, tmdb_id=tmdb_id, title=name)
    return outcome_dialog(
        request,
        DOWNLOAD_STARTED_TITLE,
        job=item,
        release_name=name,
        changed_item=item if media_type is MediaType.MOVIE else None,
        actions=JUST_ADDED,
    )


def _asked_an_admin(
    request: Request, media_type: MediaType, tmdb_id: int, name: str
) -> HTMLResponse:
    """Over a limit: an admin decides."""
    item = CardItem(media_type=media_type, tmdb_id=tmdb_id, title=name)
    return outcome_dialog(
        request,
        WAITS_FOR_ADMIN_TITLE,
        message=WAITS_FOR_ADMIN_MESSAGE,
        release_name=name,
        changed_item=item if media_type is MediaType.MOVIE else None,
        actions=TitleActions(state=WAITS_FOR_ADMIN_LABEL),
    )


def _top_per_resolution(
    groups: dict[str, list[TorrentResult]], per_resolution: int, *, matching: bool
) -> list[tuple[str, list[TorrentResult]]]:
    """The first results per resolution, in the downloader's order: those for
    the picked title, or with ``matching`` off, those for another one. The
    best-seeded one always shows, as a pack can rank below every episode."""
    picked = [
        (resolution, [r for r in results if (r.title_match is not False) is matching])
        for resolution, results in groups.items()
    ]
    return [
        (resolution, _cap(results, per_resolution)) for resolution, results in picked if results
    ]


def _cap(results: list[TorrentResult], limit: int) -> list[TorrentResult]:
    shown = results[:limit]
    best = max(results, key=lambda result: result.seeders)
    return shown if best in shown else [*shown[:-1], best]


@router.get("/partials/search/torrents", response_class=HTMLResponse, dependencies=_ADMIN)
async def torrents(
    request: Request,
    tmdb_id: int,
    title: str,
    year: str,
    media_type: MediaType,
    season: str | None = None,
    episode: str | None = None,
    query: str = "",
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    return await render_torrents(
        request, client, tmdb_id, title, year, media_type, season, episode, query
    )


@router.get(SEARCH_PROGRESS_PARTIAL_PATH, response_class=HTMLResponse, dependencies=_ADMIN)
async def search_progress(
    request: Request,
    title: str,
    year: str,
    media_type: MediaType,
    season: str | None = None,
    episode: str | None = None,
    query: str = "",
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    """The searching bar's inner block for the search the torrents step runs
    with the same fields. Idle, or unreadable, renders the fallback text and
    leaves the timed fill alone; otherwise the fill carries a live width."""
    search_query, alt_query = _search_queries(title, year, media_type, query)
    season_number, episode_number = scope_numbers(season, episode)
    progress = await client.search_progress(
        search_query,
        media_type,
        season=season_number,
        episode=episode_number,
        alt_query=alt_query,
    )
    live = progress is not None and progress.state is not SearchProgressState.IDLE
    return render(
        request,
        "partials/search_progress.html",
        {
            "progress": progress if live else None,
            "percent": round(progress.fraction * PERCENT_MAX) if live and progress else 0,
            "live_class": LIVE_FILL_CLASS,
            "search_timeout": await search_timeout_seconds(client),
        },
    )


def _search_queries(
    title: str, year: str, media_type: MediaType, query: str
) -> tuple[str, str | None]:
    """The gateway query and, when the user typed something else, the typed
    spelling as the alternate. TMDB's canonical title and release names can
    differ ("Lee Cronin's The Mummy" vs "The Mummy 2026")."""
    typed = query.strip()
    alt_query = _torrent_query(typed, year, media_type) if typed else None
    return _torrent_query(title, year, media_type), alt_query


async def render_torrents(
    request: Request,
    client: OrchestratorClient,
    tmdb_id: int,
    title: str,
    year: str,
    media_type: MediaType,
    season: str | None = None,
    episode: str | None = None,
    query: str = "",
    redo_job_id: str | None = None,
    redo_notice: str = REDO_NOTICE,
) -> HTMLResponse:
    """The torrent step: one gateway search rendered as the grouped table.
    With ``redo_job_id`` every pick replaces that job instead of starting a
    fresh download; ``redo_notice`` says which kind of job is being replaced."""
    search_query, alt_query = _search_queries(title, year, media_type, query)
    season_number, episode_number = scope_numbers(season, episode)
    response = await client.search_torrents(
        search_query,
        media_type,
        season=season_number,
        episode=episode_number,
        alt_query=alt_query,
        title=title,
        year=int(year) if year.isdecimal() else None,
    )
    if response is None:
        return _error(request, "Torrent search failed at the gateway.")
    cfg = request.app.state.config
    limit = cfg.torrent_results_per_resolution
    groups = _top_per_resolution(response.data, limit, matching=True)
    other_groups = _top_per_resolution(response.data, limit, matching=False)
    follow_item = None
    if not groups and redo_job_id is None:
        follow_item = await _follow_when_out(client, media_type, tmdb_id, title, year)
    return render(
        request,
        "partials/torrents.html",
        {
            "groups": groups,
            "other_groups": other_groups,
            "other_count": sum(len(results) for _, results in other_groups),
            "title": title,
            "year": year,
            "tmdb_id": tmdb_id,
            "media_type": media_type,
            "season": season_number,
            "episode": episode_number,
            "scope": _scope_label(season_number, episode_number),
            "query": query,
            "redo_job_id": redo_job_id,
            "redo_notice": redo_notice,
            "follow_item": follow_item,
        },
    )


def _torrent_query(title: str, year: str, media_type: MediaType) -> str:
    # Movie release names carry the year; show release names do not. A job
    # without a resolved year sends a blank one, so the query is trimmed.
    return title if media_type is MediaType.SHOW else f"{title} {year}".strip()


class ScopeError(ValueError):
    """A season or an episode that is not a whole number."""


def _scope_number(value: str) -> int:
    if not (value.isascii() and value.isdecimal()):
        raise ScopeError(value)
    return int(value)


def scope_numbers(season: str | None, episode: str | None) -> tuple[int | None, int | None]:
    """Form values to a scope: the whole series and a blank are no season, and
    an episode only counts with a season."""
    season_number = _scope_number(season) if season and season != WHOLE_SERIES else None
    episode_number = _scope_number(episode) if episode and season_number is not None else None
    return season_number, episode_number


def _scope_label(season: int | None, episode: int | None) -> str:
    if season is None:
        return ""
    if episode is None:
        return f"Season {season}"
    return f"S{season:02d}E{episode:02d}"


_SOURCE_URL = Form(...)
_MEDIA_TYPE = Form(...)
_TMDB_ID = Form(...)
_FILE_NAME = Form(...)
_SEASON = Form(None)
_EPISODE = Form(None)
_TITLE = Form(...)
_YEAR = Form("")
_PAIR = Form("")
_EXISTING = Form(ExistingCopy.ASK)
_OFFER_TEMPLATE = "partials/download_offer.html"


def is_torrent_link(source_url: str) -> bool:
    return source_url.startswith(MAGNET_PREFIX) or source_url.startswith(HTTP_PREFIX)


def _copy_choice(
    request: Request, detail: str, post_path: str, subject: str, **fields: Any
) -> HTMLResponse:
    """The movie is in the library: the same request again with the answer.
    ``subject`` says what the question is about."""
    return outcome_dialog(
        request,
        COPY_IN_LIBRARY_TITLE,
        template="partials/copy_choice.html",
        message=detail,
        subject=subject,
        post_path=post_path,
        fields={name: value for name, value in fields.items() if value is not None},
    )


@router.post(BEST_DOWNLOAD_PATH, response_class=HTMLResponse)
async def download_best(
    request: Request,
    media_type: MediaType = _MEDIA_TYPE,
    tmdb_id: int = _TMDB_ID,
    title: str = _TITLE,
    year: str = _YEAR,
    season: str | None = _SEASON,
    episode: str | None = _EPISODE,
    existing: ExistingCopy = _EXISTING,
    pair: str = _PAIR,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    """One tap: the gateway picks and starts it. Whatever it needs to ask, and
    the outcome, comes as a dialog. ``pair`` names the pressed button, whose
    list a dialog can open."""
    season_number, episode_number = scope_numbers(season, episode)
    if media_type is MediaType.SHOW and season_number is None:
        return failure_dialog(request, WHOLE_SERIES_MESSAGE, status.HTTP_422_UNPROCESSABLE_CONTENT)
    result = await client.download_best(
        BestDownloadRequest(
            media_type=media_type,
            tmdb_id=tmdb_id,
            title=title,
            year=int(year) if year.isdecimal() else None,
            season=season_number,
            episode=episode_number,
            existing=existing,
        )
    )
    subject = " ".join(
        part
        for part in (
            title,
            f"({year})" if year else "",
            _scope_label(season_number, episode_number),
        )
        if part
    )
    scope = {
        "media_type": media_type.value,
        "tmdb_id": tmdb_id,
        "season": season_number,
        "episode": episode_number,
    }
    if isinstance(result, GatewayError) and result.code == COPY_IN_LIBRARY_CODE:
        return _copy_choice(
            request,
            result.detail,
            BEST_DOWNLOAD_PATH,
            subject,
            title=title,
            year=year,
            pair=pair,
            **scope,
        )
    if not isinstance(result, BestDownloadResult):
        return failure_dialog(
            request, failure_message(result, DOWNLOAD_FAILED_MESSAGE), title=DOWNLOAD_FAILED_TITLE
        )
    if result.job_id is not None:
        return _started(request, media_type, tmdb_id, subject)
    if result.waits_for_admin:
        return _asked_an_admin(request, media_type, tmdb_id, subject)
    if result.not_out_yet:
        return await _add_when_out(request, client, tmdb_id, title, year)
    asked: dict[str, Any] = {
        "subject": subject,
        "pair": pair,
        "season": season_number,
        "episode": episode_number,
        "title_page": TITLE_PATH.format(media_type=media_type.value, tmdb_id=tmdb_id),
    }
    offer = result.offer
    if offer is None:
        return outcome_dialog(
            request,
            NOTHING_FOUND_TITLE,
            template=_OFFER_TEMPLATE,
            message=NOTHING_FOUND_MESSAGE,
            follow_item=await _follow_when_out(client, media_type, tmdb_id, title, year),
            **asked,
        )
    fields = {**scope, "source_url": offer.source_url, "file_name": offer.release_name}
    return outcome_dialog(
        request,
        LOWER_RESOLUTION_TITLE.format(resolution=result.resolution),
        template=_OFFER_TEMPLATE,
        offer=offer,
        **asked,
        fields={k: v for k, v in {**fields, "existing": existing.value}.items() if v is not None},
    )


def invalid_link(request: Request) -> HTMLResponse:
    return failure_dialog(request, "Invalid torrent link.", status.HTTP_422_UNPROCESSABLE_CONTENT)


@router.post(DOWNLOADS_PATH, response_class=HTMLResponse, dependencies=_ADMIN)
async def start_download(
    request: Request,
    source_url: str = _SOURCE_URL,
    media_type: MediaType = _MEDIA_TYPE,
    tmdb_id: int = _TMDB_ID,
    file_name: str = _FILE_NAME,
    season: str | None = _SEASON,
    episode: str | None = _EPISODE,
    existing: ExistingCopy = _EXISTING,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    """Answers with a dialog either way, so the outcome is seen wherever on the
    page the torrent was picked."""
    if not is_torrent_link(source_url):
        return invalid_link(request)
    season_number, episode_number = scope_numbers(season, episode)
    response = await client.download(
        source_url,
        media_type,
        tmdb_id,
        file_name,
        season=season_number,
        episode=episode_number,
        existing=existing,
    )
    if isinstance(response, GatewayError) and response.code == COPY_IN_LIBRARY_CODE:
        return _copy_choice(
            request,
            response.detail,
            DOWNLOADS_PATH,
            file_name,
            source_url=source_url,
            media_type=media_type.value,
            tmdb_id=tmdb_id,
            file_name=file_name,
            season=season_number,
            episode=episode_number,
        )
    if not isinstance(response, DownloadResponse):
        return failure_dialog(
            request,
            failure_message(response, DOWNLOAD_FAILED_MESSAGE),
            title=DOWNLOAD_FAILED_TITLE,
        )
    return _started(request, media_type, tmdb_id, file_name)


@router.delete("/search/cache", response_class=HTMLResponse, dependencies=_ADMIN)
async def clear_cache(request: Request, client: OrchestratorClient = _CLIENT) -> HTMLResponse:
    result = await client.clear_search_cache()
    if result is None or not result.cleared:
        return failure_dialog(request, "Could not clear the search cache.")
    return render(
        request,
        "partials/notice.html",
        {"message": "Search cache cleared; the next search runs fresh."},
    )
