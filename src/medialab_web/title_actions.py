"""What stands on a title: its state, or the one button that adds it, and the
choices beside it. See "Part 1: names" in ``docs/specs/household.md``."""

from asyncio import gather
from collections.abc import Sequence
from dataclasses import dataclass

from medialab_contracts import (
    FollowLevel,
    FollowStartMode,
    FollowState,
    MediaType,
    ReleaseKind,
    UpcomingRelease,
    UpcomingResponse,
    WatchlistItem,
)

from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    ADDING_LABEL,
    ADDING_PERCENT_TEXT,
    ALMOST_READY_LABEL,
    COMING_ON_TEXT,
    COMING_UNDATED_LABEL,
    DELAYED_LABEL,
    IN_LIBRARY_LABEL,
    JOB_STATUSES_ADDING,
    JOB_STATUSES_FINISHING,
    KEEPING_POSTED_LABEL,
    LOOKING_LABEL,
    MIN_TARGETABLE_SEASON,
    NEXT_EPISODE_TEXT,
    PERCENT_MAX,
    RETRYABLE_STATUSES,
)
from medialab_web.releases import MovieButtons, day_text, home_text, local_today, movie_buttons
from medialab_web.schemas.discover import CardItem
from medialab_web.schemas.jobs import JobView


@dataclass(frozen=True)
class TitleActions:
    state: str = ""
    """What stands in the place of the button; empty for a title nobody added."""
    note: str = ""
    """Its dates."""
    can_add: bool = False
    is_out: bool = True
    """A movie that is out is fetched now; another one when it is out."""
    can_choose: bool = False
    showtimes: bool = False
    can_post: bool = False
    """Whether news without adding is offered. An added title changes to that on Coming Up."""
    keeps_adding: bool | None = None
    """The switch of a show; ``None`` hides it."""
    is_ending: bool = False
    """A show whose chosen seasons are still being added, and nothing after them."""


JUST_ADDED = TitleActions(state=ADDING_LABEL)
"""Right after its download started."""


def adding_text(jobs: Sequence[JobView]) -> str:
    """How far the running downloads of a title are together; empty without any."""
    running = [job for job in jobs if job.status in JOB_STATUSES_ADDING]
    finishing = [job for job in jobs if job.status in JOB_STATUSES_FINISHING]
    if not running:
        return ALMOST_READY_LABEL if finishing else ""
    known = [job.progress.progress for job in running if job.progress is not None]
    if not known:
        return ADDING_LABEL
    # One that waits for its turn has nothing yet, and a finishing one everything.
    done = (sum(known) + len(finishing)) / (len(running) + len(finishing))
    return ADDING_PERCENT_TEXT.format(percent=int(done * PERCENT_MAX))


def _is_stuck(jobs: Sequence[JobView]) -> bool:
    """Whether the newest download of the title, listed first, waits for somebody."""
    return bool(jobs) and jobs[0].status in RETRYABLE_STATUSES and jobs[0].redone_by is None


async def _jobs(client: OrchestratorClient, item: CardItem) -> list[JobView]:
    response = await client.title_jobs(item.media_type, item.tmdb_id)
    return response.jobs if response else []


async def listed_item(client: OrchestratorClient, item: CardItem) -> WatchlistItem | None:
    """The title as the list has it now."""
    listed = await client.list_watchlist(media_type=item.media_type)
    found = listed.items if listed else []
    return next((entry for entry in found if entry.tmdb_id == item.tmdb_id), None)


async def actions_for(client: OrchestratorClient, item: CardItem) -> TitleActions:
    if item.media_type is MediaType.MOVIE:
        return await _movie_actions(client, item)
    return await _show_actions(client, item)


async def _movie_actions(client: OrchestratorClient, item: CardItem) -> TitleActions:
    if item.in_library:
        return TitleActions(state=IN_LIBRARY_LABEL, can_choose=True)
    jobs, release = await gather(_jobs(client, item), client.movie_release(item.tmdb_id))
    if adding := adding_text(jobs):
        return TitleActions(state=adding)
    buttons = movie_buttons(release, item.year)
    choices = {"can_choose": buttons.choose, "showtimes": buttons.showtimes}
    if _is_stuck(jobs):
        return TitleActions(state=DELAYED_LABEL, can_choose=True)
    if item.followed_level is FollowLevel.DOWNLOAD:
        home = release.home_date if release else None
        if buttons.one_tap:
            state = LOOKING_LABEL
        elif home is not None and home > local_today():
            state = COMING_ON_TEXT.format(day=day_text(home))
        else:
            state = COMING_UNDATED_LABEL
        only_home = home is not None and buttons.dates == home_text(home)
        return TitleActions(state=state, note="" if only_home else buttons.dates, **choices)
    is_posted = item.followed_level is FollowLevel.UPDATES
    return TitleActions(
        state=KEEPING_POSTED_LABEL if is_posted else "",
        note=buttons.dates,
        can_add=True,
        is_out=buttons.one_tap,
        can_post=buttons.follow and not is_posted,
        **choices,
    )


async def _show_actions(client: OrchestratorClient, item: CardItem) -> TitleActions:
    if item.followed_level is not FollowLevel.DOWNLOAD:
        return _unadded_show(item, await _jobs(client, item))
    jobs, listed, upcoming = await gather(
        _jobs(client, item), listed_item(client, item), client.upcoming()
    )
    follow = listed.follow if listed else None
    keeps_adding = follow is None or follow.new_episodes
    ahead = _next_release(upcoming, item.tmdb_id) if keeps_adding else None
    if adding := adding_text(jobs):
        state = adding
    elif item.in_library:
        state = IN_LIBRARY_LABEL
    else:
        state = _awaited(follow, upcoming, ahead, item.tmdb_id)
    is_named = ahead is not None and state == COMING_ON_TEXT.format(day=day_text(ahead.day))
    return TitleActions(
        state=state,
        note=NEXT_EPISODE_TEXT.format(day=day_text(ahead.day)) if ahead and not is_named else "",
        can_choose=True,
        keeps_adding=keeps_adding,
        is_ending=not keeps_adding,
    )


def _unadded_show(item: CardItem, jobs: list[JobView]) -> TitleActions:
    is_posted = item.followed_level is FollowLevel.UPDATES
    state = adding_text(jobs)
    if not state and item.in_library:
        state = IN_LIBRARY_LABEL
    if not state and _is_stuck(jobs):
        state = DELAYED_LABEL
    if state:
        return TitleActions(state=state, can_choose=True, keeps_adding=False)
    return TitleActions(
        state=KEEPING_POSTED_LABEL if is_posted else "",
        can_add=True,
        can_choose=True,
        can_post=not is_posted,
    )


def _next_release(upcoming: UpcomingResponse | None, tmdb_id: int) -> UpcomingRelease | None:
    ahead = [
        release
        for release in (upcoming.releases if upcoming else [])
        if release.media_type is MediaType.SHOW and release.tmdb_id == tmdb_id
    ]
    return min(ahead, key=lambda release: release.day, default=None)


def _awaited(
    follow: FollowState | None,
    upcoming: UpcomingResponse | None,
    ahead: UpcomingRelease | None,
    tmdb_id: int,
) -> str:
    """What an added show without anything in the library waits for: a day, when
    nothing that was asked for is out yet, or a copy."""
    only_new = follow is not None and follow.start.mode is FollowStartMode.NEW_ONLY
    is_first = (
        ahead is not None
        and ahead.kind is ReleaseKind.SEASON_START
        and ahead.season == MIN_TARGETABLE_SEASON
    )
    if ahead is not None and (only_new or is_first):
        return COMING_ON_TEXT.format(day=day_text(ahead.day))
    never_aired = any(
        title.media_type is MediaType.SHOW
        and title.tmdb_id == tmdb_id
        and title.is_read
        and title.last_episode_on is None
        for title in (upcoming.undated if upcoming else [])
    )
    return COMING_UNDATED_LABEL if only_new or never_aired else LOOKING_LABEL


def card_buttons(item: WatchlistItem) -> MovieButtons:
    """What a movie's card on Coming Up offers, from the daily reading of its
    dates and without a lookup."""
    return movie_buttons(item.movie.release if item.movie is not None else None, item.year)
