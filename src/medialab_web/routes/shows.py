"""The show page: seasons and episodes, each with Add and Choose buttons, the latter
enters the torrent step with its scope preset. A followed show reads its
episodes from the watchlist view, which adds what the follow submitted."""

from asyncio import gather
from collections import Counter, defaultdict
from dataclasses import dataclass

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from medialab_contracts import EpisodeState, MediaType, Season, ShowBrowseResponse, WatchlistKind

from medialab_web.auth import require_session, visitor_of
from medialab_web.client import OrchestratorClient
from medialab_web.constants import MIN_TARGETABLE_SEASON, RELEASE_SEASON_NAME_PREFIX, SHOW_PATH
from medialab_web.deps import get_client
from medialab_web.rendering import render
from medialab_web.routes.search import search_timeout_seconds
from medialab_web.schemas.discover import CardItem
from medialab_web.schemas.watchlist import FollowedShowView
from medialab_web.title_actions import actions_for

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)


def _seasons_with_episodes(
    show: ShowBrowseResponse,
) -> list[tuple[Season, list[EpisodeState]]]:
    """Seasons in number order, each paired with its episodes in episode order.
    A show whose numbering maps episodes elsewhere is grouped by release season
    instead, the split its releases (and its pack states) use."""
    if any(e.release_season is not None for e in show.episodes):
        return _release_seasons(show)
    by_season: dict[int, list[EpisodeState]] = defaultdict(list)
    for episode in show.episodes:
        by_season[episode.season].append(episode)
    return [
        (season, sorted(by_season[season.season], key=lambda e: e.episode))
        for season in sorted(show.seasons, key=lambda s: s.season)
    ]


def _release_key(episode: EpisodeState) -> tuple[int, int]:
    if episode.release_season is None or episode.release_episode is None:
        return episode.season, episode.episode
    return episode.release_season, episode.release_episode


def _release_seasons(show: ShowBrowseResponse) -> list[tuple[Season, list[EpisodeState]]]:
    by_season: dict[int, list[EpisodeState]] = defaultdict(list)
    for episode in show.episodes:
        by_season[_release_key(episode)[0]].append(episode)
    grouped: list[tuple[Season, list[EpisodeState]]] = []
    for number in sorted(by_season):
        episodes = sorted(by_season[number], key=_release_key)
        season = Season(
            season=number,
            name=f"{RELEASE_SEASON_NAME_PREFIX}{number}",
            episode_count=len(episodes),
            air_date=episodes[0].air_date,
        )
        grouped.append((season, episodes))
    return grouped


@dataclass(frozen=True)
class SeasonChoice:
    number: int
    episodes: int
    ready: int
    """How many of them are in the library."""

    @property
    def is_ready(self) -> bool:
        return self.ready >= self.episodes > 0


def season_choices(show: ShowBrowseResponse) -> list[SeasonChoice]:
    """The seasons that can be added; specials never are, so season 0 is dropped."""
    ready = Counter(episode.season for episode in show.episodes if episode.in_library)
    return [
        SeasonChoice(season.season, season.episode_count, ready[season.season])
        for season in sorted(show.seasons, key=lambda s: s.season)
        if season.season >= MIN_TARGETABLE_SEASON
    ]


def show_card(show: ShowBrowseResponse) -> CardItem:
    """The show as a poster card, so the page shares the watchlist actions."""
    return CardItem(
        tmdb_id=show.tmdb_id,
        media_type=MediaType.SHOW,
        title=show.title,
        year=show.year,
        overview=show.overview,
        poster_path=show.poster_path,
        on_watchlist=show.on_watchlist,
        watchlist_kind=show.watchlist_kind,
        follow_level=show.follow_level,
        in_library=show.in_library,
    )


def episode_list_context(show: ShowBrowseResponse) -> dict[str, object]:
    """What the episode list partial renders: seasons with episodes, the
    latest season open, and the search fields shared by every button."""
    seasons = _seasons_with_episodes(show)
    states = show.season_states() if isinstance(show, FollowedShowView) else {}
    return {
        "show": show,
        "item": show_card(show),
        "seasons": seasons,
        "latest_season": max((season.season for season, _ in seasons), default=None),
        "following": show.watchlist_kind is WatchlistKind.FOLLOWING,
        "season_states": states,
    }


async def load_show(client: OrchestratorClient, tmdb_id: int) -> ShowBrowseResponse | None:
    """The browse view, replaced by the watchlist view when the show is
    followed so each episode carries what the follow did with it."""
    show = await client.browse_show(tmdb_id)
    if show is not None and show.watchlist_kind is WatchlistKind.FOLLOWING:
        return await client.watchlist_episodes(tmdb_id) or show
    return show


@router.get(SHOW_PATH, response_class=HTMLResponse)
async def show_page(
    request: Request, tmdb_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    show = await load_show(client, tmdb_id)
    if show is None:
        return render(request, "show.html", {"show": None})
    actions, search_timeout, detail = await gather(
        actions_for(client, show_card(show), visitor_of(request)),
        search_timeout_seconds(client),
        client.title_detail(MediaType.SHOW, tmdb_id),
    )
    country = detail.country if detail else None
    return render(
        request,
        "show.html",
        {
            **episode_list_context(show),
            "actions": actions,
            "search_timeout": search_timeout,
            "origin": ", ".join(part for part in (country, show.year) if part),
        },
    )
