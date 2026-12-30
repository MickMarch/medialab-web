"""What stands on a title: its state, or the button that adds it."""

from datetime import date, timedelta
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    FollowStart,
    FollowStartMode,
    MediaType,
    MovieReleaseState,
    ReleaseKind,
    UndatedTitle,
    UpcomingRelease,
    UpcomingResponse,
    WatchlistResponse,
)

from medialab_web import title_actions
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
from tests.conftest import make_job
from tests.test_watchlist_page import SHOW_ID, _follow, _following

TODAY = date(2026, 12, 25)
SOON = TODAY + timedelta(days=5)
FOLLOWED = {"on_watchlist": True, "watchlist_kind": "following"}
POSTED = {**FOLLOWED, "follow_level": "updates"}
OUT = MovieReleaseState(home_date=TODAY - timedelta(days=9), out_at_home=True)
AHEAD = MovieReleaseState(home_date=SOON)
NEW_ONLY = FollowStart(mode=FollowStartMode.NEW_ONLY)
WHOLE = FollowStart(mode=FollowStartMode.BEGINNING)


@pytest.fixture(autouse=True)
def _today(monkeypatch):
    monkeypatch.setattr("medialab_web.releases.local_today", lambda: TODAY)
    monkeypatch.setattr(title_actions, "local_today", lambda: TODAY)


def _job(status: str, progress: float | None = None, **kw):
    live = {"progress": progress, "download_speed": 1, "eta_seconds": 9, "state": "downloading"}
    return make_job(status, progress=live if progress is not None else None, **kw)


async def _movie(client, *jobs, release=OUT, **card) -> TitleActions:
    client.title_jobs = AsyncMock(return_value=JobsResponse(status="success", jobs=list(jobs)))
    client.movie_release = AsyncMock(return_value=release)
    fields = {"tmdb_id": 1, "media_type": MediaType.MOVIE, "title": "Dune", **card}
    return await actions_for(client, CardItem(**fields))


async def _show(client, *jobs, start=None, new=True, upcoming=None, **card) -> TitleActions:
    client.title_jobs = AsyncMock(return_value=JobsResponse(status="success", jobs=list(jobs)))
    follow = _follow(start=start or WHOLE, new_episodes=new)
    listed = WatchlistResponse(items=[_following(follow=follow)] if start else [])
    client.list_watchlist = AsyncMock(return_value=listed)
    client.upcoming = AsyncMock(return_value=upcoming)
    fields = {"tmdb_id": SHOW_ID, "media_type": MediaType.SHOW, "title": "Lost", **card}
    return await actions_for(client, CardItem(**fields))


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
    assert actions == TitleActions(state=IN_LIBRARY_LABEL, can_choose=True)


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
    assert actions == TitleActions(state=IN_LIBRARY_LABEL, can_choose=True, keeps_adding=False)


async def test_a_gateway_that_does_not_answer_leaves_the_buttons(mock_client):
    movie = CardItem(tmdb_id=1, media_type=MediaType.MOVIE, title="Dune", year="1984")
    assert (await actions_for(mock_client, movie)).can_add
    show = CardItem(tmdb_id=2, media_type=MediaType.SHOW, title="Lost", **FOLLOWED)
    assert (await actions_for(mock_client, show)).keeps_adding
