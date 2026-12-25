from datetime import UTC, date, datetime
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    FollowLevel,
    FollowRequest,
    FollowStart,
    FollowStartMode,
    FollowState,
    MediaType,
    MovieAvailability,
    MovieFollowRequest,
    MovieFollowState,
    MovieQuality,
    MovieStage,
    WatchlistAddRequest,
    WatchlistKind,
    WatchlistResponse,
)

from medialab_web.constants import (
    CHECK_NOW_LABEL,
    EPISODES_LABEL,
    FOLLOW_LABEL,
    FOLLOW_LEVEL_LABELS,
    FOLLOWING_LABEL,
    IGNORED_LABEL,
    NOTHING_SUBMITTED_NOTICE,
    RETRY_LABEL,
    START_ALL_LABEL,
    SUBMITTED_LABEL,
    UNFOLLOW_LABEL,
    WANTED_LABEL,
)
from medialab_web.schemas.watchlist import FollowCheckResponse
from tests.test_discover_page import _item, _saved, _vals
from tests.test_show_page import SHOW_ID, _episode, _show

CHECKED = datetime(2026, 9, 27, 14, 3, tzinfo=UTC)
FOLLOW_PATH = "/partials/watchlist/follow"
LEVEL_PATH = FOLLOW_PATH + "/level"
ALL_TITLES = "/following?tab=all"
UPDATES_LABEL = FOLLOW_LEVEL_LABELS[FollowLevel.UPDATES]
DOWNLOAD_LEVEL_LABEL = FOLLOW_LEVEL_LABELS[FollowLevel.DOWNLOAD]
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
    assert "2 movies have updates only" in text and f">{START_ALL_LABEL}<" in text
    response = await logged_in.post("/partials/watchlist/start-all")
    assert response.headers["HX-Refresh"] == "true"
    watchlist_client.start_all_movies.assert_awaited_once_with()
    watchlist_client.start_all_movies = AsyncMock(return_value=None)
    assert (await logged_in.post("/partials/watchlist/start-all")).status_code == 502


async def test_watchlist_unreachable(logged_in, watchlist_client):
    watchlist_client.list_watchlist = AsyncMock(return_value=None)
    assert "Could not load what you follow" in (await logged_in.get(ALL_TITLES)).text


async def test_stop_calls_delete(logged_in, watchlist_client):
    params = {**SHOW_FORM, "on_watchlist": "true", "watchlist_kind": "following"}
    text = (await logged_in.delete("/partials/watchlist", params=params)).text
    watchlist_client.remove_from_watchlist.assert_awaited_once_with(MediaType.SHOW, SHOW_ID)
    assert f">{FOLLOW_LABEL}<" in text and UNFOLLOW_LABEL not in text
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
        ({"stage": MovieStage.SEARCHING}, "Searching"),
        ({"stage": MovieStage.SEARCHING, "paused": True}, "<dd>Updates only</dd>"),
        ({"stage": MovieStage.DOWNLOADING, "paused": True}, "<dd>Downloading</dd>"),
        ({"stage": MovieStage.HAS_CAM}, "Cinema recording in the library"),
        ({"stage": MovieStage.REPLACING}, "Downloading the home release"),
        ({"stage": MovieStage.STOPPED}, "Stopped"),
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
    assert _vals(page, f'hx-get="{FOLLOW_PATH}"')["view"] == "card"


async def test_movie_card_actions(logged_in, watchlist_client):
    base = f"/partials/watchlist/movie/{MOVIE_ID}"
    assert 'follow-card"' in (await logged_in.post(f"{base}/retry")).text
    watchlist_client.retry_movie.assert_awaited_once_with(MOVIE_ID)
    watchlist_client.retry_movie = AsyncMock(return_value=None)
    assert (await logged_in.post(f"{base}/retry")).status_code == 502


async def test_movie_picker_has_quality_and_resolution(logged_in, watchlist_client):
    text = (await logged_in.get(FOLLOW_PATH, params=MOVIE_FORM)).text
    watchlist_client.browse_show.assert_not_awaited()
    assert 'name="quality" value="home" checked' in text
    assert 'name="quality" value="cam_first">' in text
    assert '<option value="1080p" selected>1080p</option>' in text
    assert "in your library already" not in text
    text = (await logged_in.get(FOLLOW_PATH, params={**MOVIE_FORM, "in_library": "true"})).text
    assert "in your library already" in text


async def test_options_of_a_listed_movie_start_from_its_own(logged_in, watchlist_client):
    listed = _movie(quality=MovieQuality.CAM_FIRST, resolution="720p")
    watchlist_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[listed]))
    params = MOVIE_FORM | {"on_watchlist": "true", "watchlist_kind": "following", "view": "card"}
    text = (await logged_in.get(FOLLOW_PATH, params=params)).text
    assert 'name="quality" value="cam_first" checked' in text
    assert '<option value="720p" selected>720p</option>' in text
    response = await logged_in.put(FOLLOW_PATH, data=params | {"quality": "home"})
    assert 'follow-card"' in response.text
    watchlist_client.add_to_watchlist.assert_not_awaited()


async def test_starting_a_movie_adds_it_with_its_options(logged_in, watchlist_client):
    form = MOVIE_FORM | {"quality": "cam_first", "resolution": "720p"}
    text = (await logged_in.put(FOLLOW_PATH, data=form)).text
    assert watchlist_client.add_to_watchlist.await_args.args[:2] == (MediaType.MOVIE, MOVIE_ID)
    watchlist_client.follow_movie.assert_awaited_once_with(
        MOVIE_ID, MovieFollowRequest(quality=MovieQuality.CAM_FIRST, resolution="720p")
    )
    assert f"{FOLLOWING_LABEL}</summary>" in text and f">{UNFOLLOW_LABEL}<" in text


async def test_a_title_that_could_not_start_is_not_left_on_the_list(logged_in, watchlist_client):
    watchlist_client.follow_movie = AsyncMock(return_value=None)
    assert (await logged_in.put(FOLLOW_PATH, data=MOVIE_FORM)).status_code == 502
    watchlist_client.remove_from_watchlist.assert_awaited_once_with(MediaType.MOVIE, MOVIE_ID)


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
    assert 'hx-delete="/partials/watchlist"' in text and f">{UNFOLLOW_LABEL}<" in text
    assert _vals(text, 'hx-delete="/partials/watchlist"')["tmdb_id"] == SHOW_ID
    assert f"<summary>{EPISODES_LABEL}</summary>" in text
    assert f'hx-get="/partials/watchlist/{SHOW_ID}/episodes"' in text
    assert f'href="/shows/{SHOW_ID}"' in text


async def test_following_card_start_texts(logged_in, watchlist_client):
    def card(mode: FollowStartMode, **scope) -> str:
        return "\n".join([])  # placeholder to keep the helper local

    for mode, expected in (
        (FollowStartMode.NEW_ONLY, "New episodes"),
        (FollowStartMode.BEGINNING, "From the beginning"),
    ):
        watchlist_client.list_watchlist = AsyncMock(
            return_value=WatchlistResponse(
                items=[
                    _saved(
                        kind=WatchlistKind.FOLLOWING,
                        follow=_follow(
                            start=FollowStart(mode=mode),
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
    assert _vals(text, f'hx-post="{LEVEL_PATH}"')["level"] == "download"
    assert f">{CHECK_NOW_LABEL}<" not in text


@pytest.mark.parametrize("view", ["card", "inline"])
async def test_changing_the_level(logged_in, watchlist_client, view):
    form = SHOW_FORM | {"on_watchlist": "true", "watchlist_kind": "following", "view": view}
    text = (await logged_in.post(LEVEL_PATH, data=form | {"level": "updates"})).text
    watchlist_client.pause_follow.assert_awaited_once_with(MediaType.SHOW, SHOW_ID)
    assert ('follow-card"' in text) is (view == "card")
    assert _vals(text, f'hx-post="{LEVEL_PATH}"')["level"] == "download"
    text = (await logged_in.post(LEVEL_PATH, data=form | {"level": "download"})).text
    watchlist_client.resume_follow.assert_awaited_once_with(MediaType.SHOW, SHOW_ID)
    assert _vals(text, f'hx-post="{LEVEL_PATH}"')["level"] == "updates"
    watchlist_client.resume_follow = AsyncMock(return_value=None)
    failed = await logged_in.post(LEVEL_PATH, data=form | {"level": "download"})
    assert failed.status_code == 502


@pytest.mark.parametrize("level", list(FollowLevel))
@pytest.mark.parametrize("form", [MOVIE_FORM, SHOW_FORM])
async def test_the_picker_starts_with_the_level(logged_in, watchlist_client, form, level):
    text = (await logged_in.get(FOLLOW_PATH, params=form)).text
    assert 'name="level" value="download" checked' in text and 'value="updates">' in text
    assert text.index('name="level"') < text.index('class="download-options"')
    await logged_in.put(FOLLOW_PATH, data=form | {"level": level.value})
    call = watchlist_client.follow_movie if form is MOVIE_FORM else watchlist_client.follow_show
    assert call.await_args.args[1].level is level


async def test_the_options_of_a_card_leave_the_level_alone(logged_in, watchlist_client):
    watchlist_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[_movie()]))
    params = MOVIE_FORM | {"on_watchlist": "true", "watchlist_kind": "following", "view": "card"}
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


# --- follow picker ---


async def test_follow_picker_renders_start_scope_and_resolution(logged_in, watchlist_client):
    text = (await logged_in.get(FOLLOW_PATH, params=SHOW_FORM)).text
    watchlist_client.browse_show.assert_awaited_once_with(SHOW_ID)
    assert f'hx-put="{FOLLOW_PATH}"' in text
    for mode in ("new_only", "from", "beginning"):
        assert f'name="mode" value="{mode}"' in text
    assert 'name="mode" value="new_only" checked' in text
    assert '<option value="1" data-episodes="2">Season 1</option>' in text
    assert '<option value="2" data-episodes="1">Season 2</option>' in text
    # episode options up to the longest season; season 1 has two, so none is hidden
    assert 'name="episode"' in text and '<option value="2">2</option>' in text
    assert " hidden>" not in text and '<option value="3">3</option>' not in text
    assert '<option value="1080p" selected>1080p</option>' in text
    assert '<option value="4K">4K</option>' in text and '<option value="720p">720p</option>' in text
    assert 'name="tmdb_id" value="1396"' in text


async def test_follow_picker_unreachable(logged_in, watchlist_client):
    watchlist_client.browse_show = AsyncMock(return_value=None)
    assert (await logged_in.get(FOLLOW_PATH, params=SHOW_FORM)).status_code == 502


async def test_follow_cancel_restores_the_actions(logged_in, watchlist_client):
    text = (await logged_in.get(f"{FOLLOW_PATH}/button", params=SHOW_FORM)).text
    assert f'hx-get="{FOLLOW_PATH}"' in text and UNFOLLOW_LABEL not in text


async def test_follow_from_saves_first_then_posts_season_and_episode(logged_in, watchlist_client):
    form = {**SHOW_FORM, "mode": "from", "season": "2", "episode": "3", "resolution": "720p"}
    response = await logged_in.put(FOLLOW_PATH, data=form)
    assert response.status_code == 200
    watchlist_client.add_to_watchlist.assert_awaited_once_with(
        MediaType.SHOW,
        SHOW_ID,
        WatchlistAddRequest(
            title="Breaking Bad", year="2008", poster_path="/dune.jpg", overview="Desert planet."
        ),
    )
    watchlist_client.follow_show.assert_awaited_once_with(
        SHOW_ID,
        FollowRequest(
            start=FollowStart(mode=FollowStartMode.FROM, season=2, episode=3), resolution="720p"
        ),
    )
    assert (
        f"{FOLLOWING_LABEL}</summary>" in response.text and f">{UNFOLLOW_LABEL}<" in response.text
    )
    assert f">{FOLLOW_LABEL}<" not in response.text


async def test_follow_new_only_posts_no_scope_and_skips_the_save_when_saved(
    logged_in, watchlist_client
):
    form = {
        **SHOW_FORM,
        "on_watchlist": "true",
        "watchlist_kind": "saved",
        "mode": "new_only",
        "season": "2",
        "episode": "3",
    }
    response = await logged_in.put(FOLLOW_PATH, data=form)
    assert response.status_code == 200
    watchlist_client.add_to_watchlist.assert_not_awaited()
    watchlist_client.follow_show.assert_awaited_once_with(
        SHOW_ID, FollowRequest(start=FollowStart(mode=FollowStartMode.NEW_ONLY), resolution="1080p")
    )


async def test_follow_beginning_posts_no_scope(logged_in, watchlist_client):
    form = {**SHOW_FORM, "mode": "beginning", "season": "1", "episode": "1"}
    await logged_in.put(FOLLOW_PATH, data=form)
    watchlist_client.follow_show.assert_awaited_once_with(
        SHOW_ID, FollowRequest(start=FollowStart(mode=FollowStartMode.BEGINNING))
    )


async def test_follow_from_without_a_scope_is_rejected(logged_in, watchlist_client):
    response = await logged_in.put(FOLLOW_PATH, data={**SHOW_FORM, "mode": "from"})
    assert response.status_code == 422
    watchlist_client.follow_show.assert_not_awaited()


async def test_follow_failures_render_errors(logged_in, watchlist_client):
    form = {**SHOW_FORM, "mode": "new_only"}
    watchlist_client.add_to_watchlist = AsyncMock(return_value=None)
    assert (await logged_in.put(FOLLOW_PATH, data=form)).status_code == 502
    watchlist_client.follow_show.assert_not_awaited()
    watchlist_client.add_to_watchlist = AsyncMock(return_value=_saved())
    watchlist_client.follow_show = AsyncMock(return_value=None)
    response = await logged_in.put(FOLLOW_PATH, data=form)
    assert response.status_code == 502 and "Could not follow it" in response.text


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
    text = (await logged_in.get(FOLLOW_PATH, params=SHOW_FORM)).text
    assert '<option value="auto" selected>Auto (Seasons)</option>' in text
    assert '<option value="tmdb">TMDB</option>' in text
    assert '<option value="group:g1">Seasons (4 seasons, 64 episodes)</option>' in text
    assert 'name="prefer_multi_audio"' in text


async def test_follow_picker_without_groups_has_no_numbering_select(logged_in, watchlist_client):
    text = (await logged_in.get(FOLLOW_PATH, params=SHOW_FORM)).text
    assert 'name="numbering"' not in text
    assert 'name="prefer_multi_audio"' in text


async def test_follow_posts_group_numbering_and_dual_audio(logged_in, watchlist_client):
    form = {
        **SHOW_FORM,
        "mode": "beginning",
        "numbering": "group:g1",
        "prefer_multi_audio": "true",
    }
    assert (await logged_in.put(FOLLOW_PATH, data=form)).status_code == 200
    body = watchlist_client.follow_show.await_args.args[1]
    assert body.numbering.value == "group" and body.episode_group_id == "g1"
    assert body.prefer_multi_audio is True


async def test_follow_defaults_to_auto_numbering_without_audio_preference(
    logged_in, watchlist_client
):
    form = {**SHOW_FORM, "mode": "beginning"}
    assert (await logged_in.put(FOLLOW_PATH, data=form)).status_code == 200
    body = watchlist_client.follow_show.await_args.args[1]
    assert body.numbering.value == "auto" and body.episode_group_id is None
    assert body.prefer_multi_audio is False


@pytest.mark.parametrize("is_movie", [True, False])
async def test_a_failed_start_keeps_a_title_that_was_on_already(
    logged_in, watchlist_client, is_movie
):
    listed = _movie() if is_movie else _following()
    watchlist_client.add_to_watchlist = AsyncMock(return_value=listed)
    watchlist_client.follow_movie = AsyncMock(return_value=None)
    watchlist_client.follow_show = AsyncMock(return_value=None)
    form = MOVIE_FORM if is_movie else {**SHOW_FORM, "mode": "new_only"}
    assert (await logged_in.put(FOLLOW_PATH, data=form)).status_code == 502
    watchlist_client.remove_from_watchlist.assert_not_awaited()


@pytest.mark.parametrize("answer", [None, WatchlistResponse(items=[])])
async def test_options_that_cannot_be_read_are_not_shown_as_defaults(
    logged_in, watchlist_client, answer
):
    watchlist_client.list_watchlist = AsyncMock(return_value=answer)
    params = MOVIE_FORM | {"on_watchlist": "true", "watchlist_kind": "following", "view": "card"}
    assert (await logged_in.get(FOLLOW_PATH, params=params)).status_code == 502


async def test_stopping_from_a_card_asks_first(logged_in, watchlist_client):
    watchlist_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[_movie()]))
    text = (await logged_in.get(ALL_TITLES)).text
    assert 'hx-confirm="Stop following ' in text


async def test_cam_until_then_names_the_cinema_date_before_it(logged_in, watchlist_client):
    movie = _movie(quality=MovieQuality.CAM_FIRST)
    movie.movie.stage = MovieStage.WAITING
    movie.movie.last_checked_at = datetime(2026, 1, 1, tzinfo=UTC)
    movie.movie.availability = MovieAvailability(cinema_date=date(2999, 5, 1))
    watchlist_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[movie]))
    assert "Waiting for cinemas on 2999-05-01" in (await logged_in.get(ALL_TITLES)).text
