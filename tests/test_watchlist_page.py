import re
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock

import httpx
import pytest
from medialab_contracts import (
    FollowStart,
    FollowStartMode,
    FollowState,
    MediaType,
    MovieAvailability,
    MovieFollowState,
    MovieQuality,
    MovieStage,
    Season,
    WatchlistKind,
    WatchlistResponse,
)

from medialab_web.constants import (
    ADD_LABEL,
    ADD_SHOW_PARTIAL_PATH,
    ADDING_LABEL,
    CHECK_NOW_LABEL,
    EPISODES_LABEL,
    IGNORED_LABEL,
    KEEP_ADDING_LABEL,
    KEEP_ADDING_PARTIAL_PATH,
    LOOKING_LABEL,
    NOTHING_SUBMITTED_NOTICE,
    RETRY_LABEL,
    START_ALL_LABEL,
    STOP_ADDING_LABEL,
    SUBMITTED_LABEL,
    WANTED_LABEL,
)
from medialab_web.schemas.watchlist import FollowCheckResponse
from tests.test_discover_page import _item, _saved, _vals
from tests.test_show_page import SHOW_ID, _episode, _show

CHECKED = datetime(2026, 9, 27, 14, 3, tzinfo=UTC)
FOLLOW_PATH = "/partials/watchlist/follow"
LEVEL_PATH = FOLLOW_PATH + "/level"
ALL_TITLES = "/following?tab=all"
MOVIE_ID = 5
MOVIE_FORM = _item(tmdb_id=MOVIE_ID, title="Heat").model_dump(mode="json") | {"year": "1995"}
SHOW_FORM = {
    **_item(media_type=MediaType.SHOW, tmdb_id=SHOW_ID, title="Breaking Bad").model_dump(
        mode="json"
    ),
    "year": "2008",
}


def _follow(**kw) -> FollowState:
    base = {
        "start": FollowStart(mode=FollowStartMode.FROM, season=2, episode=3),
        "resolution": "1080p",
        "followed_at": CHECKED,
        "last_checked_at": CHECKED,
        "last_submitted": "S02E05",
    }
    return FollowState(**{**base, **kw})


def _following(**kw):
    return _saved(**{"kind": WatchlistKind.FOLLOWING, "follow": _follow(), **kw})


def _movie(**kw):
    state = {"followed_at": CHECKED, "last_checked_at": CHECKED, **kw}
    return _saved(
        tmdb_id=MOVIE_ID,
        media_type=MediaType.MOVIE,
        title="Heat",
        kind=WatchlistKind.FOLLOWING,
        movie=MovieFollowState(**state),
    )


@pytest.fixture
def watchlist_client(mock_client):
    mock_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[]))
    mock_client.add_to_watchlist = AsyncMock(return_value=_saved())
    mock_client.remove_from_watchlist = AsyncMock(return_value=True)
    mock_client.follow_show = AsyncMock(return_value=_following())
    mock_client.follow_movie = AsyncMock(return_value=_movie())
    mock_client.start_all_movies = AsyncMock(return_value=WatchlistResponse(items=[]))
    mock_client.retry_movie = AsyncMock(return_value=_movie())
    mock_client.pause_follow = AsyncMock(return_value=_following(follow=_follow(paused=True)))
    mock_client.resume_follow = AsyncMock(return_value=_following())
    mock_client.check_follow = AsyncMock(return_value=FollowCheckResponse(submitted=["S02E06"]))
    mock_client.browse_show = AsyncMock(return_value=_show())
    mock_client.episode_groups = AsyncMock(return_value=None)
    mock_client.watchlist_episodes = AsyncMock(
        return_value=_show(
            on_watchlist=True,
            watchlist_kind=WatchlistKind.FOLLOWING,
            episodes=[
                _episode(1, 1, submitted="submitted"),
                _episode(1, 2, submitted="ignored"),
                _episode(2, 1, wanted=True),
            ],
        )
    )
    mock_client.retry_episode = AsyncMock(return_value=True)
    return mock_client


# --- page and tabs ---


@pytest.mark.parametrize("old", ["/wishlist", "/watchlist"])
@pytest.mark.parametrize("query", ["", "?media_type=movie"])
async def test_old_addresses_lead_to_the_page(logged_in, old, query):
    response = await logged_in.get(old + query)
    assert response.status_code == 308
    assert response.headers["location"] == f"/following{query}"


async def test_one_list_with_a_toggle(logged_in, watchlist_client):
    text = (await logged_in.get(ALL_TITLES)).text
    watchlist_client.list_watchlist.assert_awaited_once_with(media_type=None)
    assert 'href="/following?tab=all&amp;media_type=movie"' in text
    assert 'href="/following?tab=all&amp;media_type=show"' in text
    assert 'aria-selected="true" aria-current="page">All</a>' in text
    assert "Nothing here yet" in text and START_ALL_LABEL not in text


async def test_the_toggle_filters_by_media_type(logged_in, watchlist_client):
    text = (await logged_in.get("/following", params={"media_type": "movie"})).text
    watchlist_client.list_watchlist.assert_awaited_once_with(media_type=MediaType.MOVIE)
    assert 'aria-selected="true" aria-current="page">Movies</a>' in text


async def test_movies_with_updates_only_offer_to_download_all(logged_in, watchlist_client):
    watchlist_client.list_watchlist = AsyncMock(
        return_value=WatchlistResponse(items=[_movie(paused=True), _movie(paused=True), _movie()])
    )
    text = (await logged_in.get(ALL_TITLES)).text
    assert "2 movies are only keeping you posted" in text and f">{START_ALL_LABEL}<" in text
    response = await logged_in.post("/partials/watchlist/start-all")
    assert response.headers["HX-Refresh"] == "true"
    watchlist_client.start_all_movies.assert_awaited_once_with()
    watchlist_client.start_all_movies = AsyncMock(return_value=None)
    assert (await logged_in.post("/partials/watchlist/start-all")).status_code == 502


async def test_watchlist_unreachable(logged_in, watchlist_client):
    watchlist_client.list_watchlist = AsyncMock(return_value=None)
    assert "Could not load what is coming up" in (await logged_in.get(ALL_TITLES)).text


async def test_stop_calls_delete(logged_in, watchlist_client):
    params = {**SHOW_FORM, "on_watchlist": "true", "watchlist_kind": "following"}
    text = (await logged_in.delete("/partials/watchlist", params=params)).text
    watchlist_client.remove_from_watchlist.assert_awaited_once_with(MediaType.SHOW, SHOW_ID)
    assert f">{ADD_LABEL}<" in text and KEEP_ADDING_LABEL not in text
    watchlist_client.remove_from_watchlist = AsyncMock(return_value=False)
    assert (await logged_in.delete("/partials/watchlist", params=params)).status_code == 502


# --- movie card ---


@pytest.mark.parametrize(
    ("state", "text"),
    [
        ({"last_checked_at": None}, "Not checked yet"),
        ({}, "Waiting for the home release"),
        (
            {"availability": MovieAvailability(home_date="2027-02-01")},
            "Waiting for the home release on 2027-02-01",
        ),
        ({"stage": MovieStage.SEARCHING}, LOOKING_LABEL),
        ({"stage": MovieStage.SEARCHING, "paused": True}, "<dd>Keeping you posted</dd>"),
        ({"stage": MovieStage.DOWNLOADING, "paused": True}, f"<dd>{ADDING_LABEL}</dd>"),
        ({"stage": MovieStage.HAS_CAM}, "Cinema recording in the library"),
        ({"stage": MovieStage.REPLACING}, "Adding the home release"),
        ({"stage": MovieStage.STOPPED}, "Delayed"),
    ],
)
async def test_movie_card_says_where_it_stands(logged_in, watchlist_client, state, text):
    watchlist_client.list_watchlist = AsyncMock(
        return_value=WatchlistResponse(items=[_movie(**state)])
    )
    page = (await logged_in.get(ALL_TITLES)).text
    assert text in page
    assert "Home release, 1080p" in page
    retry = f'hx-post="/partials/watchlist/movie/{MOVIE_ID}/retry"'
    assert (retry in page) is (state.get("stage") is MovieStage.STOPPED)
    assert f'hx-get="{FOLLOW_PATH}"' in page


async def test_movie_card_actions(logged_in, watchlist_client):
    base = f"/partials/watchlist/movie/{MOVIE_ID}"
    assert 'follow-card"' in (await logged_in.post(f"{base}/retry")).text
    watchlist_client.retry_movie.assert_awaited_once_with(MOVIE_ID)
    watchlist_client.retry_movie = AsyncMock(return_value=None)
    assert (await logged_in.post(f"{base}/retry")).status_code == 502


async def test_options_of_a_listed_movie_start_from_its_own(logged_in, watchlist_client):
    listed = _movie(quality=MovieQuality.CAM_FIRST, resolution="720p")
    watchlist_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[listed]))
    params = MOVIE_FORM | {"on_watchlist": "true", "watchlist_kind": "following"}
    text = (await logged_in.get(FOLLOW_PATH, params=params)).text
    assert 'name="quality" value="cam_first" checked' in text
    assert '<option value="720p" selected>720p</option>' in text
    response = await logged_in.put(FOLLOW_PATH, data=params | {"quality": "home"})
    assert 'follow-card"' in response.text
    watchlist_client.add_to_watchlist.assert_not_awaited()


# --- show card ---


async def test_following_card_shows_state_and_the_actions(logged_in, watchlist_client):
    watchlist_client.list_watchlist = AsyncMock(
        return_value=WatchlistResponse(items=[_following()])
    )
    text = (await logged_in.get(ALL_TITLES)).text
    assert 'follow-card"' in text and "Breaking Bad" in text
    assert "From S02E03" in text and "1080p" in text
    assert "2026-09-27 14:03" in text and "S02E05" in text
    follow = f"/partials/watchlist/show/{SHOW_ID}/follow"
    assert _vals(text, f'hx-post="{LEVEL_PATH}"')["level"] == "updates"
    assert text.count(f'hx-post="{LEVEL_PATH}"') == 1
    assert f'hx-post="{follow}/check"' in text and f">{CHECK_NOW_LABEL}<" in text
    assert 'hx-delete="/partials/watchlist"' in text and f">{STOP_ADDING_LABEL}<" in text
    assert _vals(text, 'hx-delete="/partials/watchlist"')["tmdb_id"] == SHOW_ID
    assert f"<summary>{EPISODES_LABEL}</summary>" in text
    assert f'hx-get="/partials/watchlist/{SHOW_ID}/episodes"' in text
    assert f'href="/shows/{SHOW_ID}"' in text


async def test_following_card_start_texts(logged_in, watchlist_client):
    for start, expected in (
        (FollowStart(mode=FollowStartMode.NEW_ONLY), "<dd>Only new episodes</dd>"),
        (FollowStart(mode=FollowStartMode.BEGINNING), "<dd>The whole show, and new episodes</dd>"),
        (FollowStart(mode=FollowStartMode.SEASONS, seasons=[1, 3]), "Seasons 1, 3, and new"),
    ):
        watchlist_client.list_watchlist = AsyncMock(
            return_value=WatchlistResponse(
                items=[
                    _saved(
                        kind=WatchlistKind.FOLLOWING,
                        follow=_follow(
                            start=start,
                            last_checked_at=None,
                            last_submitted=None,
                        ),
                    )
                ]
            )
        )
        text = (await logged_in.get(ALL_TITLES)).text
        assert expected in text
        assert text.count("never") == 2


async def test_a_card_with_updates_only_offers_the_download(logged_in, watchlist_client):
    watchlist_client.list_watchlist = AsyncMock(
        return_value=WatchlistResponse(items=[_following(follow=_follow(paused=True))])
    )
    text = (await logged_in.get(ALL_TITLES)).text
    # A show asks what to add, on its page.
    assert f'hx-post="{LEVEL_PATH}"' not in text
    assert re.search(rf'<a class="button" href="[^"]*show/{SHOW_ID}"', text)
    assert f">{CHECK_NOW_LABEL}<" not in text


async def test_changing_the_level(logged_in, watchlist_client):
    form = SHOW_FORM | {"on_watchlist": "true", "watchlist_kind": "following"}
    text = (await logged_in.post(LEVEL_PATH, data=form | {"level": "updates"})).text
    watchlist_client.pause_follow.assert_awaited_once_with(MediaType.SHOW, SHOW_ID)
    assert 'follow-card"' in text
    text = (await logged_in.post(LEVEL_PATH, data=form | {"level": "download"})).text
    watchlist_client.resume_follow.assert_awaited_once_with(MediaType.SHOW, SHOW_ID)
    assert _vals(text, f'hx-post="{LEVEL_PATH}"')["level"] == "updates"
    watchlist_client.resume_follow = AsyncMock(return_value=None)
    failed = await logged_in.post(LEVEL_PATH, data=form | {"level": "download"})
    assert failed.status_code == 502


async def test_the_options_of_a_card_leave_the_level_alone(logged_in, watchlist_client):
    watchlist_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[_movie()]))
    params = MOVIE_FORM | {"on_watchlist": "true", "watchlist_kind": "following"}
    assert 'name="level"' not in (await logged_in.get(FOLLOW_PATH, params=params)).text
    await logged_in.put(FOLLOW_PATH, data=params)
    assert watchlist_client.follow_movie.await_args.args[1].level is None


async def test_check_now_reports_what_was_submitted(logged_in, watchlist_client):
    text = (await logged_in.post(f"/partials/watchlist/show/{SHOW_ID}/follow/check")).text
    watchlist_client.check_follow.assert_awaited_once_with(MediaType.SHOW, SHOW_ID)
    assert "Started S02E06." in text
    watchlist_client.check_follow = AsyncMock(return_value=FollowCheckResponse(submitted=[]))
    text = (await logged_in.post(f"/partials/watchlist/show/{SHOW_ID}/follow/check")).text
    assert NOTHING_SUBMITTED_NOTICE in text
    watchlist_client.check_follow = AsyncMock(return_value=None)
    assert (
        await logged_in.post(f"/partials/watchlist/show/{SHOW_ID}/follow/check")
    ).status_code == 502


# --- episodes and Retry ---


async def test_episodes_partial_carries_follow_badges_and_retry(logged_in, watchlist_client):
    text = (await logged_in.get(f"/partials/watchlist/{SHOW_ID}/episodes")).text
    watchlist_client.watchlist_episodes.assert_awaited_once_with(SHOW_ID)
    assert "S01E01" in text and "S02E01" in text
    assert text.count(SUBMITTED_LABEL) == 1
    assert text.count(IGNORED_LABEL) == 1
    assert text.count(WANTED_LABEL) == 1
    assert text.count(f">{RETRY_LABEL}<") == 2
    retry = f'hx-delete="/partials/watchlist/{SHOW_ID}/episodes/1/2/submission"'
    assert retry in text
    assert 'hx-target="closest .episodes-slot"' in text[text.index(retry) :]
    assert text.count('hx-get="/partials/search/torrents"') == 5


async def test_episodes_partial_failure(logged_in, watchlist_client):
    watchlist_client.watchlist_episodes = AsyncMock(return_value=None)
    response = await logged_in.get(f"/partials/watchlist/{SHOW_ID}/episodes")
    assert response.status_code == 502


async def test_retry_clears_the_submission_and_re_renders(logged_in, watchlist_client):
    response = await logged_in.delete(f"/partials/watchlist/{SHOW_ID}/episodes/1/2/submission")
    assert response.status_code == 200
    watchlist_client.retry_episode.assert_awaited_once_with(SHOW_ID, 1, 2)
    watchlist_client.watchlist_episodes.assert_awaited_once_with(SHOW_ID)
    assert "S01E02" in response.text
    watchlist_client.retry_episode = AsyncMock(return_value=False)
    response = await logged_in.delete(f"/partials/watchlist/{SHOW_ID}/episodes/1/2/submission")
    assert response.status_code == 502


# --- adding a show ---

LISTED = SHOW_FORM | {"on_watchlist": "true", "watchlist_kind": "following"}


async def _add(logged_in, **form) -> httpx.Response:
    return await logged_in.post(ADD_SHOW_PARTIAL_PATH, data=SHOW_FORM | form)


async def test_the_form_asks_what_to_add(logged_in, watchlist_client):
    watchlist_client.browse_show.return_value = _show(
        status="Returning Series",
        seasons=[Season(season=n, name="", episode_count=2) for n in (0, 1, 2)],
        episodes=[_episode(1, 1, in_library=True), _episode(1, 2), _episode(2, 1, in_library=True)]
        + [_episode(2, 2, in_library=True)],
    )
    text = (await logged_in.get(ADD_SHOW_PARTIAL_PATH, params=SHOW_FORM)).text
    assert 'name="part" value="whole" checked' in text
    assert 'name="part" value="seasons">' in text and 'name="part" value="new">' in text
    assert "2 episodes, 1 ready" in text and "2 episodes, ready to watch" in text
    assert 'name="seasons" value="0"' not in text
    assert 'name="keep_adding" value="true" checked' in text
    assert '<option value="">From the settings</option>' in text
    assert 'name="tmdb_id" value="1396"' in text


async def test_an_ended_show_has_no_new_episodes(logged_in, watchlist_client):
    text = (await logged_in.get(ADD_SHOW_PARTIAL_PATH, params=SHOW_FORM)).text
    assert 'name="part" value="new"' not in text
    assert 'name="keep_adding" value="true">' in text


async def test_the_form_without_the_show(logged_in, watchlist_client):
    watchlist_client.browse_show = AsyncMock(return_value=None)
    assert (await logged_in.get(ADD_SHOW_PARTIAL_PATH, params=SHOW_FORM)).status_code == 502


async def test_cancel_restores_the_button(logged_in, watchlist_client):
    text = (await logged_in.get(f"{FOLLOW_PATH}/button", params=SHOW_FORM)).text
    assert f'hx-get="{ADD_SHOW_PARTIAL_PATH}"' in text


@pytest.mark.parametrize(
    ("form", "sent"),
    [
        (
            {"part": "whole", "keep_adding": "true"},
            {"start": {"mode": "beginning", "seasons": []}, "new_episodes": True},
        ),
        (
            {"part": "seasons", "seasons": ["2", "1"], "resolution": "720p"},
            {
                "start": {"mode": "seasons", "seasons": [1, 2]},
                "new_episodes": False,
                "resolution": "720p",
            },
        ),
        # A season that was ticked before another part was chosen does not count.
        (
            {"part": "new", "seasons": ["2"]},
            {"start": {"mode": "new_only", "seasons": []}, "new_episodes": True},
        ),
    ],
)
async def test_adding_a_show_sends_what_was_chosen(logged_in, watchlist_client, form, sent):
    watchlist_client.list_watchlist = AsyncMock(
        return_value=WatchlistResponse(items=[_following()])
    )
    text = (await _add(logged_in, **form)).text
    request = watchlist_client.follow_show.await_args.args[1]
    body = request.model_dump(mode="json", exclude_unset=True)
    assert body == sent | {"level": "download", "prefer_multi_audio": False, "numbering": "auto"}
    assert ADD_SHOW_PARTIAL_PATH not in text and KEEP_ADDING_LABEL in text
    watchlist_client.add_to_watchlist.assert_awaited_once()


async def test_some_seasons_need_one(logged_in, watchlist_client):
    response = await _add(logged_in, part="seasons")
    assert response.status_code == 422 and "at least one season" in response.text
    watchlist_client.follow_show.assert_not_awaited()


async def test_a_show_that_could_not_be_added(logged_in, watchlist_client):
    watchlist_client.follow_show = AsyncMock(return_value=None)
    assert (await _add(logged_in)).status_code == 502
    watchlist_client.remove_from_watchlist.assert_awaited_once_with(MediaType.SHOW, SHOW_ID)
    watchlist_client.add_to_watchlist = AsyncMock(return_value=None)
    watchlist_client.follow_show.reset_mock()
    assert (await _add(logged_in)).status_code == 502
    watchlist_client.follow_show.assert_not_awaited()


# --- the switch ---


async def _switch(logged_in, client, *, to: bool, start: FollowStart, **state) -> httpx.Response:
    listed = _following(follow=_follow(start=start, prefer_multi_audio=True, **state))
    client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[listed]))
    form = LISTED | ({"on": "true"} if to else {})
    return await logged_in.post(KEEP_ADDING_PARTIAL_PATH, data=form)


@pytest.mark.parametrize("to", [True, False])
async def test_the_switch_keeps_the_other_options(logged_in, watchlist_client, to):
    start = FollowStart(mode=FollowStartMode.SEASONS, seasons=[1])
    response = await _switch(logged_in, watchlist_client, to=to, start=start, resolution="720p")
    assert response.status_code == 200
    sent = watchlist_client.follow_show.await_args.args[1]
    assert (sent.start, sent.resolution, sent.new_episodes) == (start, "720p", to)
    assert sent.prefer_multi_audio and sent.level is None
    watchlist_client.remove_from_watchlist.assert_not_awaited()


async def test_a_show_with_only_new_episodes_leaves_the_list(logged_in, watchlist_client):
    start = FollowStart(mode=FollowStartMode.NEW_ONLY)
    watchlist_client.title_jobs = AsyncMock(return_value=None)

    async def remove(*_) -> bool:
        watchlist_client.list_watchlist.return_value = WatchlistResponse(items=[])
        return True

    watchlist_client.remove_from_watchlist = AsyncMock(side_effect=remove)
    text = (await _switch(logged_in, watchlist_client, to=False, start=start)).text
    watchlist_client.remove_from_watchlist.assert_awaited_once_with(MediaType.SHOW, SHOW_ID)
    watchlist_client.follow_show.assert_not_awaited()
    assert ADD_SHOW_PARTIAL_PATH in text


@pytest.mark.parametrize("to", [True, False])
async def test_the_switch_of_an_old_page_keeps_what_was_chosen_since(
    logged_in, watchlist_client, to
):
    whole = _following(follow=_follow(start=FollowStart(mode=FollowStartMode.BEGINNING)))
    watchlist_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[whole]))
    form = SHOW_FORM | ({"on": "true"} if to else {})
    assert (await logged_in.post(KEEP_ADDING_PARTIAL_PATH, data=form)).status_code == 200
    sent = watchlist_client.follow_show.await_args.args[1]
    assert (sent.start.mode, sent.new_episodes) == (FollowStartMode.BEGINNING, to)


async def test_the_switch_of_a_show_that_left_the_list_is_drawn_again(logged_in, watchlist_client):
    form = LISTED | {"in_library": "true"}
    response = await logged_in.post(KEEP_ADDING_PARTIAL_PATH, data=form)
    assert response.status_code == 200 and " checked" not in response.text
    watchlist_client.follow_show.assert_not_awaited()


@pytest.mark.parametrize(
    "wrong", [{"numbering": "x"}, {"numbering": "group:"}, {"seasons": "0"}, {"resolution": "x"}]
)
async def test_a_choice_that_was_not_offered_is_refused(logged_in, watchlist_client, wrong):
    assert (await _add(logged_in, **wrong)).status_code == 422
    watchlist_client.follow_show.assert_not_awaited()


async def test_the_switch_adds_a_show_from_the_library(logged_in, watchlist_client):
    form = SHOW_FORM | {"in_library": "true"}
    await logged_in.post(KEEP_ADDING_PARTIAL_PATH, data=form | {"on": "true"})
    assert watchlist_client.follow_show.await_args.args[1].start.mode is FollowStartMode.NEW_ONLY
    watchlist_client.follow_show.reset_mock()
    await logged_in.post(KEEP_ADDING_PARTIAL_PATH, data=form)
    watchlist_client.follow_show.assert_not_awaited()
    watchlist_client.follow_show = AsyncMock(return_value=None)
    failed = await logged_in.post(KEEP_ADDING_PARTIAL_PATH, data=form | {"on": "true"})
    assert failed.status_code == 502


async def test_a_switch_without_its_options_changes_nothing(logged_in, watchlist_client):
    watchlist_client.list_watchlist = AsyncMock(return_value=None)
    assert (await logged_in.post(KEEP_ADDING_PARTIAL_PATH, data=LISTED)).status_code == 502
    watchlist_client.follow_show.assert_not_awaited()
    watchlist_client.remove_from_watchlist.assert_not_awaited()


async def test_watchlist_requires_login(client):
    assert (await client.get("/following")).status_code == 303
    assert (await client.put(FOLLOW_PATH, data={})).status_code == 303


# --- season packs ---

from medialab_contracts import SeasonFollowMode, SeasonFollowState  # noqa: E402

from medialab_web.constants import (  # noqa: E402
    EPISODE_BY_EPISODE_LABEL,
    PACK_NOT_FOUND_TEXT,
    RETRY_LONGER_LABEL,
    RETRY_SEEDERS_LABEL,
    RETRYING_PACK_LABEL,
    SEASON_PACK_LABEL,
)
from medialab_web.schemas.watchlist import FollowedShowView  # noqa: E402

DECISION_PATH = f"/partials/watchlist/{SHOW_ID}/seasons/1/decision"


def _followed_view(*states: SeasonFollowState) -> FollowedShowView:
    show = _show(
        on_watchlist=True,
        watchlist_kind=WatchlistKind.FOLLOWING,
        episodes=[_episode(1, 1, wanted=True), _episode(1, 2, wanted=True), _episode(2, 1)],
    )
    return FollowedShowView(**show.model_dump(), seasons_follow=list(states))


async def test_season_without_a_state_renders_no_pack_controls(logged_in, watchlist_client):
    watchlist_client.watchlist_episodes = AsyncMock(return_value=_followed_view())
    text = (await logged_in.get(f"/partials/watchlist/{SHOW_ID}/episodes")).text
    assert PACK_NOT_FOUND_TEXT not in text and SEASON_PACK_LABEL not in text
    assert "seasons/1/decision" not in text


async def test_not_found_season_offers_the_three_choices(logged_in, watchlist_client):
    watchlist_client.watchlist_episodes = AsyncMock(
        return_value=_followed_view(
            SeasonFollowState(season=1, mode=SeasonFollowMode.PACK_NOT_FOUND, attempts=1)
        )
    )
    text = (await logged_in.get(f"/partials/watchlist/{SHOW_ID}/episodes")).text
    assert PACK_NOT_FOUND_TEXT in text
    for label, mode in (
        (RETRY_LONGER_LABEL, "pack_retry_timeout"),
        (RETRY_SEEDERS_LABEL, "pack_retry_seeders"),
        (EPISODE_BY_EPISODE_LABEL, "episodes"),
    ):
        assert f">{label}<" in text, label
        assert f'hx-post="{DECISION_PATH}" hx-vals=\'{{"mode": "{mode}"}}\'' in text, mode
    assert text.count('hx-target="closest .episodes-slot"') >= 3
    assert "seasons/2/decision" not in text


async def test_pack_states_render_as_badges(logged_in, watchlist_client):
    watchlist_client.watchlist_episodes = AsyncMock(
        return_value=_followed_view(
            SeasonFollowState(season=1, mode=SeasonFollowMode.PACK, attempts=1, job_id="job-9"),
            SeasonFollowState(season=2, mode=SeasonFollowMode.PACK_RETRY_SEEDERS, attempts=1),
        )
    )
    text = (await logged_in.get(f"/partials/watchlist/{SHOW_ID}/episodes")).text
    assert f'href="/jobs#job-job-9">{SEASON_PACK_LABEL}<' in text
    assert f">{RETRYING_PACK_LABEL}<" in text
    assert PACK_NOT_FOUND_TEXT not in text
    watchlist_client.watchlist_episodes = AsyncMock(
        return_value=_followed_view(
            SeasonFollowState(season=1, mode=SeasonFollowMode.EPISODES, attempts=2)
        )
    )
    text = (await logged_in.get(f"/partials/watchlist/{SHOW_ID}/episodes")).text
    assert f'class="badge pack">{EPISODE_BY_EPISODE_LABEL}<' in text


async def test_decision_posts_the_mode_and_re_renders_the_episodes(logged_in, watchlist_client):
    watchlist_client.decide_season = AsyncMock(
        return_value=SeasonFollowState(season=1, mode=SeasonFollowMode.EPISODES, attempts=1)
    )
    watchlist_client.watchlist_episodes = AsyncMock(
        return_value=_followed_view(
            SeasonFollowState(season=1, mode=SeasonFollowMode.EPISODES, attempts=1)
        )
    )
    response = await logged_in.post(DECISION_PATH, data={"mode": "episodes"})
    assert response.status_code == 200
    watchlist_client.decide_season.assert_awaited_once_with(SHOW_ID, 1, SeasonFollowMode.EPISODES)
    assert f">{EPISODE_BY_EPISODE_LABEL}<" in response.text
    watchlist_client.decide_season = AsyncMock(return_value=None)
    assert (await logged_in.post(DECISION_PATH, data={"mode": "episodes"})).status_code == 502


def test_follow_form_resolutions_are_the_pick_resolutions() -> None:
    from medialab_contracts import PICK_RESOLUTIONS

    from medialab_web.rendering import templates

    assert templates.env.globals["follow_resolutions"] == PICK_RESOLUTIONS


# --- numbering and dual audio ---


async def test_follow_picker_lists_numberings_when_the_show_has_groups(logged_in, watchlist_client):
    from medialab_contracts import EpisodeGroupInfo, EpisodeGroupsResponse

    watchlist_client.episode_groups = AsyncMock(
        return_value=EpisodeGroupsResponse(
            tmdb_id=SHOW_ID,
            groups=[EpisodeGroupInfo(id="g1", name="Seasons", group_count=4, episode_count=64)],
            auto_group_id="g1",
        )
    )
    text = (await logged_in.get(ADD_SHOW_PARTIAL_PATH, params=SHOW_FORM)).text
    assert '<option value="auto" selected>Auto (Seasons)</option>' in text
    assert '<option value="tmdb">TMDB</option>' in text
    assert '<option value="group:g1">Seasons (4 seasons, 64 episodes)</option>' in text
    assert 'name="prefer_multi_audio"' in text


async def test_follow_picker_without_groups_has_no_numbering_select(logged_in, watchlist_client):
    text = (await logged_in.get(ADD_SHOW_PARTIAL_PATH, params=SHOW_FORM)).text
    assert 'name="numbering"' not in text
    assert 'name="prefer_multi_audio"' in text


async def test_a_numbering_can_be_chosen(logged_in, watchlist_client):
    form = {"numbering": "group:g1", "prefer_multi_audio": "true"}
    assert (await _add(logged_in, **form)).status_code == 200
    body = watchlist_client.follow_show.await_args.args[1]
    assert body.numbering.value == "group" and body.episode_group_id == "g1"
    assert body.prefer_multi_audio is True


@pytest.mark.parametrize("is_movie", [True, False])
async def test_a_failed_start_keeps_a_title_that_was_on_already(
    logged_in, watchlist_client, is_movie
):
    listed = _movie() if is_movie else _following()
    watchlist_client.add_to_watchlist = AsyncMock(return_value=listed)
    watchlist_client.follow_movie = AsyncMock(return_value=None)
    watchlist_client.follow_show = AsyncMock(return_value=None)
    watchlist_client.resume_follow = AsyncMock(return_value=None)
    form = MOVIE_FORM if is_movie else SHOW_FORM
    assert (await logged_in.post(f"{FOLLOW_PATH}/now", data=form)).status_code == 502
    watchlist_client.remove_from_watchlist.assert_not_awaited()


@pytest.mark.parametrize("answer", [None, WatchlistResponse(items=[])])
async def test_options_that_cannot_be_read_are_not_shown_as_defaults(
    logged_in, watchlist_client, answer
):
    watchlist_client.list_watchlist = AsyncMock(return_value=answer)
    params = MOVIE_FORM | {"on_watchlist": "true", "watchlist_kind": "following"}
    assert (await logged_in.get(FOLLOW_PATH, params=params)).status_code == 502


async def test_stopping_from_a_card_asks_first(logged_in, watchlist_client):
    watchlist_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[_movie()]))
    text = (await logged_in.get(ALL_TITLES)).text
    assert 'hx-confirm="Remove: Heat?' in text


async def test_cam_until_then_names_the_cinema_date_before_it(logged_in, watchlist_client):
    movie = _movie(quality=MovieQuality.CAM_FIRST)
    movie.movie.stage = MovieStage.WAITING
    movie.movie.last_checked_at = datetime(2026, 1, 1, tzinfo=UTC)
    movie.movie.availability = MovieAvailability(cinema_date=date(2999, 5, 1))
    watchlist_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[movie]))
    assert "Waiting for cinemas on 2999-05-01" in (await logged_in.get(ALL_TITLES)).text
