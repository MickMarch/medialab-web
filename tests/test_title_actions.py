"""What stands on a title: its state, or the button that adds it."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    EMERGENCY_CALLER,
    AddedBy,
    Caller,
    FollowStart,
    FollowStartMode,
    MediaType,
    MovieFollowState,
    MovieReleaseState,
    MovieStage,
    ReleaseKind,
    Role,
    UndatedTitle,
    UpcomingRelease,
    UpcomingResponse,
    WatchlistItem,
    WatchlistResponse,
)

from medialab_web import title_actions
from medialab_web.auth import Visitor
from medialab_web.constants import (
    ADDING_LABEL,
    ALMOST_READY_LABEL,
    COMING_UNDATED_LABEL,
    DELAYED_LABEL,
    IN_LIBRARY_LABEL,
    KEEPING_POSTED_LABEL,
    LOOKING_LABEL,
)
from medialab_web.schemas.discover import CardItem
from medialab_web.schemas.jobs import JobsResponse
from medialab_web.title_actions import TitleActions, actions_for
from tests.conftest import ALEX_ID, make_job, make_person
from tests.test_watchlist_page import SHOW_ID, _follow, _following

TODAY = date(2026, 12, 25)
SOON = TODAY + timedelta(days=5)
FOLLOWED = {"on_watchlist": True, "watchlist_kind": "following"}
POSTED = {**FOLLOWED, "follow_level": "updates"}
OUT = MovieReleaseState(home_date=TODAY - timedelta(days=9), out_at_home=True)
AHEAD = MovieReleaseState(home_date=SOON)
NEW_ONLY = FollowStart(mode=FollowStartMode.NEW_ONLY)
WHOLE = FollowStart(mode=FollowStartMode.BEGINNING)

ADMIN = Visitor(EMERGENCY_CALLER, Caller(role=Role.ADMIN))


@pytest.fixture(autouse=True)
def _today(monkeypatch):
    monkeypatch.setattr("medialab_web.releases.local_today", lambda: TODAY)
    monkeypatch.setattr(title_actions, "local_today", lambda: TODAY)


def _job(status: str, progress: float | None = None, **kw):
    live = {"progress": progress, "download_speed": 1, "eta_seconds": 9, "state": "downloading"}
    return make_job(status, progress=live if progress is not None else None, **kw)


def _movie_state(stage: MovieStage) -> MovieFollowState:
    return MovieFollowState(followed_at=datetime(2026, 12, 1, tzinfo=UTC), stage=stage)


def _listed(card, *, follow=None, movie=None) -> WatchlistResponse:
    """The list as the card tells it."""
    if not card.get("on_watchlist"):
        return WatchlistResponse(items=[])
    paused = {"paused": card.get("follow_level") == "updates"}
    if movie is None:
        return WatchlistResponse(items=[_following(follow=follow.model_copy(update=paused))])
    entry = WatchlistItem(
        tmdb_id=1,
        media_type=MediaType.MOVIE,
        kind="following",
        title="Dune",
        added_at=movie.followed_at,
        movie=movie.model_copy(update=paused),
    )
    return WatchlistResponse(items=[entry])


async def _movie(client, *jobs, release=OUT, stage=MovieStage.WAITING, **card) -> TitleActions:
    client.title_jobs = AsyncMock(return_value=JobsResponse(status="success", jobs=list(jobs)))
    client.movie_release = AsyncMock(return_value=release)
    client.list_watchlist = AsyncMock(return_value=_listed(card, movie=_movie_state(stage)))
    fields = {"tmdb_id": 1, "media_type": MediaType.MOVIE, "title": "Dune", **card}
    return await actions_for(client, CardItem(**fields), ADMIN)


async def _show(client, *jobs, start=None, new=True, upcoming=None, **card) -> TitleActions:
    client.title_jobs = AsyncMock(return_value=JobsResponse(status="success", jobs=list(jobs)))
    follow = _follow(start=start or WHOLE, new_episodes=new)
    client.list_watchlist = AsyncMock(return_value=_listed(card, follow=follow))
    client.upcoming = AsyncMock(return_value=upcoming)
    fields = {"tmdb_id": SHOW_ID, "media_type": MediaType.SHOW, "title": "Lost", **card}
    return await actions_for(client, CardItem(**fields), ADMIN)


@pytest.mark.parametrize(
    ("jobs", "state"),
    [
        ([_job("DOWNLOADING", 0.409)], "Adding, 40%"),
        ([_job("DOWNLOAD_SUBMITTED")], ADDING_LABEL),
        ([_job("DOWNLOADING", 0.5), _job("SCAN")], "Adding, 75%"),
        ([_job("DOWNLOADING", 0.6), _job("DOWNLOAD_SUBMITTED")], "Adding, 30%"),
        ([_job("RENAME")], ALMOST_READY_LABEL),
        ([_job("FAILED")], DELAYED_LABEL),
        ([_job("NEEDS_ATTENTION"), _job("DONE")], DELAYED_LABEL),
        ([_job("DONE"), _job("FAILED")], ""),
        ([_job("FAILED", redone_by="x")], ""),
        ([], ""),
    ],
)
async def test_the_downloads_of_a_title_are_its_state(mock_client, jobs, state):
    actions = await _movie(mock_client, *jobs)
    assert actions.state == state and actions.can_add is (state == "")


async def test_a_movie_in_the_library_is_ready_whatever_else_runs(mock_client):
    actions = await _movie(mock_client, _job("DOWNLOADING", 0.1), in_library=True)
    assert replace(actions, item=None) == TitleActions(state=IN_LIBRARY_LABEL, can_choose=True)


@pytest.mark.parametrize(
    ("release", "state"),
    [
        (OUT, LOOKING_LABEL),
        (AHEAD, "Coming 30 December"),
        (MovieReleaseState(cinema_date=SOON), COMING_UNDATED_LABEL),
    ],
)
async def test_an_added_movie_says_what_it_waits_for(mock_client, release, state):
    actions = await _movie(mock_client, release=release, **FOLLOWED)
    assert actions.state == state and not actions.can_add
    assert "Out at home" not in actions.note


async def test_a_title_with_only_news_can_still_be_added(mock_client):
    for actions in (
        await _movie(mock_client, release=AHEAD, **POSTED),
        await _show(mock_client, **POSTED),
    ):
        assert actions.state == KEEPING_POSTED_LABEL
        assert actions.can_add and not actions.can_post


def _ahead(kind=ReleaseKind.EPISODE, season=2) -> UpcomingResponse:
    title = {"tmdb_id": SHOW_ID, "media_type": MediaType.SHOW, "title": "Lost"}
    episode = 4 if kind is ReleaseKind.EPISODE else None
    release = UpcomingRelease(**title, kind=kind, day=SOON, season=season, episode=episode)
    movie = release.model_copy(update={"media_type": MediaType.MOVIE, "day": TODAY})
    return UpcomingResponse(releases=[movie, release], undated=[])


@pytest.mark.parametrize(
    ("options", "state", "note"),
    [
        ({"start": WHOLE, "in_library": True}, IN_LIBRARY_LABEL, "Next episode 30 December."),
        ({"start": WHOLE}, LOOKING_LABEL, "Next episode 30 December."),
        ({"start": NEW_ONLY}, "Coming 30 December", ""),
        ({"start": WHOLE, "new": False, "in_library": True}, IN_LIBRARY_LABEL, ""),
    ],
)
async def test_an_added_show_names_its_next_episode(mock_client, options, state, note):
    actions = await _show(mock_client, upcoming=_ahead(), **options, **FOLLOWED)
    assert (actions.state, actions.note) == (state, note)
    assert actions.keeps_adding is options.get("new", True)
    assert actions.is_ending is not actions.keeps_adding and not actions.can_add


async def test_a_show_that_did_not_start_yet_is_coming(mock_client):
    first = _ahead(ReleaseKind.SEASON_START, season=1)
    assert (await _show(mock_client, start=WHOLE, upcoming=first, **FOLLOWED)).state == (
        "Coming 30 December"
    )
    undated = UndatedTitle(
        tmdb_id=SHOW_ID, media_type=MediaType.SHOW, title="Lost", is_read=True, awaited_season=1
    )
    upcoming = UpcomingResponse(releases=[], undated=[undated])
    actions = await _show(mock_client, start=WHOLE, upcoming=upcoming, **FOLLOWED)
    assert actions.state == COMING_UNDATED_LABEL


async def test_a_show_that_is_coming_in_says_so_before_what_is_there(mock_client):
    downloading = _job("DOWNLOADING", 0.4)
    for card in (FOLLOWED, {}):
        actions = await _show(mock_client, downloading, in_library=True, **card)
        assert actions.state == "Adding, 40%"


async def test_a_show_from_the_library_has_its_switch_off(mock_client):
    actions = await _show(mock_client, in_library=True)
    ready = TitleActions(state=IN_LIBRARY_LABEL, can_choose=True, keeps_adding=False)
    assert replace(actions, item=None) == ready


async def test_a_gateway_that_does_not_answer_leaves_the_buttons(mock_client):
    movie = CardItem(tmdb_id=1, media_type=MediaType.MOVIE, title="Dune", year="1984")
    assert (await actions_for(mock_client, movie, ADMIN)).can_add
    show = CardItem(tmdb_id=2, media_type=MediaType.SHOW, title="Lost", **FOLLOWED)
    actions = await actions_for(mock_client, show, ADMIN)
    assert (actions.item, actions.keeps_adding) == (show, None)


async def test_the_list_decides_when_the_page_is_old(mock_client):
    """Added since the row was drawn, and off the list since."""
    client = mock_client
    client.title_jobs = AsyncMock(return_value=None)
    client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[_following()]))
    fields = {"tmdb_id": SHOW_ID, "media_type": MediaType.SHOW, "title": "Lost"}
    added = await actions_for(client, CardItem(**fields), ADMIN)
    assert added.item is not None and added.item.following
    assert (added.can_add, added.keeps_adding) == (False, True)
    client.list_watchlist.return_value = WatchlistResponse(items=[])
    gone = await actions_for(client, CardItem(**fields, **FOLLOWED, in_library=True), ADMIN)
    assert (gone.state, gone.keeps_adding) == (IN_LIBRARY_LABEL, False)


async def test_a_copy_that_failed_is_delayed(mock_client):
    failed = _job("NEEDS_ATTENTION")
    assert (await _show(mock_client, failed, start=WHOLE, **FOLLOWED)).state == DELAYED_LABEL
    movie = await _movie(mock_client, _job("DELETED"), stage=MovieStage.STOPPED, **FOLLOWED)
    assert movie.state == DELAYED_LABEL


@pytest.mark.parametrize("new", [True, False])
async def test_a_chosen_season_that_is_ahead_tells_its_day(mock_client, new):
    ahead = _ahead(ReleaseKind.SEASON_START, season=4)
    chosen = FollowStart(mode=FollowStartMode.SEASONS, seasons=[4])
    actions = await _show(mock_client, start=chosen, new=new, upcoming=ahead, **FOLLOWED)
    assert (actions.state, actions.note) == ("Coming 30 December", "")


async def test_a_show_with_news_only_asks_what_to_add_also_when_some_is_there(mock_client):
    """Its card on Coming Up sends to its page for that."""
    posted = {"on_watchlist": True, "watchlist_kind": "following", "follow_level": "updates"}
    actions = await _show(mock_client, in_library=True, **posted)
    assert (actions.state, actions.can_add, actions.keeps_adding) == (IN_LIBRARY_LABEL, True, None)


# --- a general user ---

ALEX = Visitor("s", Caller(person=make_person(), name="Alex", role=Role.GENERAL))


@pytest.mark.parametrize(("who", "may_change"), [(ALEX_ID, True), ("b" * 32, False)])
async def test_whoever_added_it_may_change_it(mock_client, who, may_change):
    listed = _listed(FOLLOWED, movie=_movie_state(MovieStage.WAITING))
    listed.items[0].added_by = AddedBy(id=who, name="Somebody")
    listed.items[0].waits_for_admin = True
    await _movie(mock_client, **FOLLOWED)
    mock_client.list_watchlist = AsyncMock(return_value=listed)
    card = CardItem(tmdb_id=1, media_type=MediaType.MOVIE, title="Dune", **FOLLOWED)
    actions = await actions_for(mock_client, card, ALEX)
    assert actions.may_change is may_change
    assert actions.state == "Waits for an admin"


async def test_a_general_user_adds_and_nothing_more(general, mock_client):
    await _movie(mock_client)
    mock_client.get_settings = AsyncMock(return_value=None)
    card = {"tmdb_id": "1", "media_type": "movie", "title": "Dune"}
    text = (await general.get("/partials/discover/detail", params=card)).text
    assert "Add to Library" in text
    for hidden in ("Choose a version", "Just keep me posted"):
        assert hidden not in text
