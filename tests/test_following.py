"""Follow: which buttons a movie gets, what an empty search offers, and Upcoming."""

from datetime import date, timedelta
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    BestDownloadResult,
    EndedTitle,
    FollowLevel,
    MediaType,
    MovieInCinemas,
    MovieReleaseState,
    ReleaseKind,
    TitleDetail,
    TitleEnding,
    UndatedTitle,
    UpcomingRelease,
    UpcomingResponse,
    WatchlistKind,
    WatchlistResponse,
)

from medialab_web import releases
from medialab_web.constants import (
    ANOTHER_VERSION_LABEL,
    BEST_DOWNLOAD_PATH,
    CHOOSE_LABEL,
    FOLLOW_LABEL,
    FOLLOW_LEVEL_LABELS,
    FOLLOW_NEW_EPISODES_LABEL,
    FOLLOW_NOW_PARTIAL_PATH,
    FOLLOW_WHEN_OUT_LABEL,
    FOLLOWING_LABEL,
    ONE_TAP_LABEL,
    SHOWTIMES_LABEL,
    UPCOMING_ENDED_LABEL,
    UPCOMING_LATER_LABEL,
    UPCOMING_SOON_LABEL,
    UPCOMING_UNDATED_LABEL,
)
from medialab_web.schemas.tmdb import TmdbMediaDetailResponse
from medialab_web.schemas.torrents import TorrentSearchResponse
from tests.test_discover_page import _detail_params, _vals
from tests.test_watchlist_page import _following, _movie

TODAY = date(2026, 12, 25)
DETAIL = "/partials/discover/detail"
FOLLOWED = {"on_watchlist": True, "watchlist_kind": "following"}
HOME = date(2027, 2, 3)
CINEMA = date(2026, 12, 30)

OUT = MovieReleaseState(home_date=date(2026, 12, 1), out_at_home=True)
IN_CINEMAS = MovieReleaseState(cinema_date=date(2026, 12, 18), home_date=HOME, in_cinemas=True)
AHEAD = MovieReleaseState(cinema_date=CINEMA, home_date=HOME)


@pytest.fixture(autouse=True)
def _today(monkeypatch):
    monkeypatch.setattr(releases, "local_today", lambda: TODAY)


def _labels(text: str) -> set[str]:
    shown = (ONE_TAP_LABEL, CHOOSE_LABEL, FOLLOW_LABEL, SHOWTIMES_LABEL, ANOTHER_VERSION_LABEL)
    return {label for label in shown if f">{label}<" in text}


# --- the buttons of a title ---


@pytest.mark.parametrize(
    ("release", "labels", "dates"),
    [
        (OUT, {ONE_TAP_LABEL, CHOOSE_LABEL}, ""),
        (
            IN_CINEMAS,
            {CHOOSE_LABEL, FOLLOW_LABEL, SHOWTIMES_LABEL},
            ">Out at home 3 February 2027.<",
        ),
        (AHEAD, {FOLLOW_LABEL}, ">In cinemas 30 December. Out at home 3 February 2027.<"),
        (None, {ONE_TAP_LABEL, CHOOSE_LABEL, FOLLOW_LABEL}, ""),
    ],
)
@pytest.mark.parametrize("page", ["card", "title"])
async def test_a_movie_has_the_buttons_that_fit(
    logged_in, mock_client, release, labels, dates, page
):
    mock_client.movie_release = AsyncMock(return_value=release)
    mock_client.title_detail = AsyncMock(
        return_value=TitleDetail(media_type=MediaType.MOVIE, tmdb_id=1, title="Dune")
    )
    if page == "card":
        text = (await logged_in.get(DETAIL, params=_detail_params())).text
    else:
        text = (await logged_in.get("/titles/movie/1")).text
    assert _labels(text) == labels
    assert dates in text and ("Out at home" in text) is bool(dates)


@pytest.mark.parametrize(
    ("year", "labels"),
    [("1987", {ONE_TAP_LABEL, CHOOSE_LABEL, FOLLOW_LABEL}), ("2027", {FOLLOW_LABEL})],
)
async def test_without_any_date_the_year_decides(logged_in, mock_client, year, labels):
    mock_client.movie_release = AsyncMock(return_value=MovieReleaseState())
    text = (await logged_in.get(DETAIL, params=_detail_params(year=year))).text
    assert _labels(text) == labels


async def test_a_movie_in_the_library_has_only_another_version(logged_in, mock_client):
    text = (await logged_in.get(DETAIL, params=_detail_params(in_library=True))).text
    assert _labels(text) == {ANOTHER_VERSION_LABEL}
    mock_client.movie_release.assert_not_awaited()


@pytest.mark.parametrize("level", list(FollowLevel))
async def test_a_followed_title_shows_its_level(logged_in, mock_client, level):
    params = _detail_params(**FOLLOWED, follow_level=level.value, in_library=True)
    text = (await logged_in.get(DETAIL, params=params)).text
    assert f"{FOLLOWING_LABEL}</summary>" in text and FOLLOW_LABEL not in _labels(text)
    assert f'aria-label="{FOLLOW_LEVEL_LABELS[level]}"' in text
    other = _vals(text, 'hx-post="/partials/watchlist/follow/level"')
    assert other["level"] != level.value and other["follow_level"] == level.value


async def test_stopping_brings_back_only_what_fits(logged_in, mock_client):
    mock_client.remove_from_watchlist = AsyncMock(return_value=True)
    mock_client.movie_release = AsyncMock(return_value=OUT)
    params = _detail_params(**FOLLOWED)
    text = (await logged_in.delete("/partials/watchlist", params=params)).text
    assert _labels(text) == set() and FOLLOWING_LABEL not in text
    mock_client.movie_release = AsyncMock(return_value=AHEAD)
    text = (await logged_in.delete("/partials/watchlist", params=params)).text
    assert _labels(text) == {FOLLOW_LABEL}


async def test_showtimes_is_a_plain_search_link(logged_in, mock_client):
    mock_client.movie_release = AsyncMock(return_value=IN_CINEMAS)
    params = _detail_params(title="Tom & Jerry: What's up?")
    text = (await logged_in.get(DETAIL, params=params)).text
    href = "https://www.google.com/search?q=Tom+%26+Jerry%3A+What%27s+up%3F+showtimes+near+me"
    assert f'href="{href}" target="_blank" rel="noopener noreferrer"' in text


@pytest.mark.parametrize(
    ("state", "labels"),
    [
        ({"release": AHEAD}, set()),
        ({"release": AHEAD, "paused": True, "last_checked_at": None}, set()),
        ({"release": IN_CINEMAS}, {CHOOSE_LABEL, SHOWTIMES_LABEL}),
        ({"release": IN_CINEMAS, "paused": True}, {CHOOSE_LABEL, SHOWTIMES_LABEL}),
        ({"release": OUT}, {ONE_TAP_LABEL, CHOOSE_LABEL}),
        ({"release": MovieReleaseState()}, {ONE_TAP_LABEL, CHOOSE_LABEL}),
        ({"release": None}, {ONE_TAP_LABEL, CHOOSE_LABEL}),
    ],
)
async def test_the_card_of_a_followed_movie_fits_too(logged_in, mock_client, state, labels):
    mock_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[_movie(**state)]))
    mock_client.get_settings = AsyncMock(return_value=None)
    assert _labels((await logged_in.get("/following?tab=all")).text) == labels


# --- follow from an offer ---

MOVIE = {"media_type": "movie", "tmdb_id": 1, "title": "Dune", "year": "2021"}


def _nothing_found(mock_client) -> None:
    mock_client.download_best = AsyncMock(return_value=BestDownloadResult(resolution="1080p"))
    mock_client.search_torrents = AsyncMock(
        return_value=TorrentSearchResponse(status="success", message="", data={})
    )


async def _searches(logged_in) -> list[str]:
    return [
        (await logged_in.post(BEST_DOWNLOAD_PATH, data=MOVIE)).text,
        (await logged_in.get("/partials/search/torrents", params=MOVIE)).text,
    ]


async def test_an_empty_search_offers_to_follow(logged_in, mock_client):
    _nothing_found(mock_client)
    for text in await _searches(logged_in):
        assert f">{FOLLOW_WHEN_OUT_LABEL}<" in text
        assert _vals(text, f'hx-post="{FOLLOW_NOW_PARTIAL_PATH}"')["tmdb_id"] == 1


@pytest.mark.parametrize(
    ("flags", "offered"),
    [
        ({"in_library": True}, False),
        ({**FOLLOWED, "follow_level": "download"}, False),
        ({**FOLLOWED, "follow_level": "updates"}, True),
    ],
)
async def test_the_offer_fits_what_the_title_is(logged_in, mock_client, flags, offered):
    _nothing_found(mock_client)
    mock_client.title_detail = AsyncMock(
        return_value=TitleDetail(media_type=MediaType.MOVIE, tmdb_id=1, title="Dune", **flags)
    )
    for text in await _searches(logged_in):
        assert (FOLLOW_WHEN_OUT_LABEL in text) is offered


async def test_a_show_season_not_found_offers_nothing(logged_in, mock_client):
    _nothing_found(mock_client)
    params = MOVIE | {"media_type": "show", "season": "1"}
    text = (await logged_in.get("/partials/search/torrents", params=params)).text
    assert FOLLOW_WHEN_OUT_LABEL not in text


async def test_the_download_step_of_a_show_offers_new_episodes(logged_in, mock_client):
    mock_client.search_tmdb_show = AsyncMock(
        return_value=TmdbMediaDetailResponse(status="success", message="", data={"seasons": []})
    )
    params = {"tmdb_id": 2, "title": "Lost", "year": "2004"}
    text = (await logged_in.get("/partials/search/scope", params=params)).text
    assert f">{FOLLOW_NEW_EPISODES_LABEL}<" in text
    mock_client.title_detail = AsyncMock(
        return_value=TitleDetail(media_type=MediaType.SHOW, tmdb_id=2, title="Lost", **FOLLOWED)
    )
    text = (await logged_in.get("/partials/search/scope", params=params)).text
    assert FOLLOW_NEW_EPISODES_LABEL not in text


async def test_follow_now_downloads_and_updates_the_page(logged_in, mock_client):
    mock_client.add_to_watchlist = AsyncMock(return_value=_movie())
    followed = _movie().model_copy(update={"tmdb_id": 1})
    mock_client.follow_movie = AsyncMock(return_value=followed)
    text = (await logged_in.post(FOLLOW_NOW_PARTIAL_PATH, data=MOVIE)).text
    assert mock_client.follow_movie.await_args.args[1].level is FollowLevel.DOWNLOAD
    assert "Following Dune" in text
    assert 'id="follow-movie-1" hx-swap-oob="innerHTML"' in text
    assert 'id="follow-movie-1-badge" hx-swap-oob="true"' in text
    assert 'id="follow-movie-1-card" hx-swap-oob="true"' in text


async def test_the_badge_follows_every_change(logged_in, mock_client):
    page = (await logged_in.get(DETAIL, params=_detail_params(tmdb_id=1))).text
    assert page.count('id="follow-movie-1-badge"') == 1 and "hx-swap-oob" not in page
    mock_client.pause_follow = AsyncMock(return_value=_movie(paused=True))
    form = _detail_params(tmdb_id=1, **FOLLOWED, follow_level="download") | {"level": "updates"}
    text = (await logged_in.post("/partials/watchlist/follow/level", data=form)).text
    badge = text.split('id="follow-movie-1-badge" hx-swap-oob="true">')[1].split("</svg>")[0]
    assert FOLLOW_LEVEL_LABELS[FollowLevel.UPDATES] in badge
    mock_client.remove_from_watchlist = AsyncMock(return_value=True)
    mock_client.movie_release = AsyncMock(return_value=OUT)
    text = (await logged_in.delete("/partials/watchlist", params=form)).text
    assert 'id="follow-movie-1-badge" hx-swap-oob="true"></span>' in text


async def test_downloading_everything_asks_first(logged_in, mock_client):
    mock_client.list_watchlist = AsyncMock(
        return_value=WatchlistResponse(items=[_movie(paused=True), _movie(paused=True)])
    )
    mock_client.get_settings = AsyncMock(return_value=None)
    text = (await logged_in.get("/following?tab=all")).text
    assert 'hx-confirm="Download 2 movies automatically?' in text


async def test_follow_now_of_a_show_takes_new_episodes(logged_in, mock_client):
    mock_client.add_to_watchlist = AsyncMock(return_value=_following())
    mock_client.follow_show = AsyncMock(return_value=_following())
    show = MOVIE | {"media_type": "show"}
    assert (await logged_in.post(FOLLOW_NOW_PARTIAL_PATH, data=show)).status_code == 200
    request = mock_client.follow_show.await_args.args[1]
    assert request.start.mode.value == "new_only" and request.level is FollowLevel.DOWNLOAD


async def test_follow_now_keeps_the_options_of_a_followed_title(logged_in, mock_client):
    mock_client.resume_follow = AsyncMock(return_value=_movie())
    form = MOVIE | {"on_watchlist": "true", "watchlist_kind": "following"}
    assert (await logged_in.post(FOLLOW_NOW_PARTIAL_PATH, data=form)).status_code == 200
    mock_client.resume_follow.assert_awaited_once_with(MediaType.MOVIE, 1)
    mock_client.resume_follow = AsyncMock(return_value=None)
    assert (await logged_in.post(FOLLOW_NOW_PARTIAL_PATH, data=form)).status_code == 502


# --- upcoming ---


def _release(kind: ReleaseKind, days: int, title: str = "Dune", **kw) -> UpcomingRelease:
    is_show = kind in (ReleaseKind.EPISODE, ReleaseKind.SEASON_START)
    media_type = MediaType.SHOW if is_show else MediaType.MOVIE
    day = TODAY + timedelta(days=days)
    return UpcomingRelease(tmdb_id=1, media_type=media_type, title=title, kind=kind, day=day, **kw)


def _upcoming(*ahead: UpcomingRelease, undated: tuple[UndatedTitle, ...] = ()) -> AsyncMock:
    return AsyncMock(return_value=UpcomingResponse(releases=list(ahead), undated=list(undated)))


async def test_upcoming_opens_first_and_groups_by_nearness(logged_in, mock_client):
    mock_client.upcoming = _upcoming(
        _release(ReleaseKind.HOME, 3, level=FollowLevel.UPDATES),
        _release(ReleaseKind.EPISODE, 7, "Stick", season=2, episode=10),
        _release(ReleaseKind.SEASON_START, 8, "Silo", season=4),
        undated=(UndatedTitle(tmdb_id=9, media_type=MediaType.SHOW, title="Severance"),),
    )
    text = (await logged_in.get("/following")).text
    order = [
        UPCOMING_SOON_LABEL,
        ">Dune</a>",
        "Out at home, 28 December",
        ">Stick, season 2 episode 10</a>",
        ">1 January 2027</span>",
        UPCOMING_LATER_LABEL,
        ">Silo, season 4</a>",
        "Starts 2 January 2027",
        UPCOMING_UNDATED_LABEL,
        'href="/titles/show/9">Severance</a>',
    ]
    places = [text.index(part) for part in order]
    assert places == sorted(places)
    assert SHOWTIMES_LABEL not in text
    assert text.count('<span class="badge">Show</span>') == 3
    assert text.count('<span class="badge">Movie</span>') == 1
    assert text.count(f"<title>{FOLLOW_LEVEL_LABELS[FollowLevel.UPDATES]}</title>") == 1


async def test_what_is_in_cinemas_comes_first(logged_in, mock_client):
    movie = {"tmdb_id": 1, "media_type": MediaType.MOVIE}
    playing = [
        MovieInCinemas(**movie, title="Dune", home_date=TODAY + timedelta(days=3)),
        MovieInCinemas(**movie, title="Heat"),
    ]
    mock_client.upcoming = AsyncMock(
        return_value=UpcomingResponse(
            releases=[_release(ReleaseKind.HOME, 3)], in_cinemas=playing, undated=[]
        )
    )
    text = (await logged_in.get("/following")).text
    top = text.split(UPCOMING_SOON_LABEL)[0]
    order = ["In cinemas now", ">Dune</a>", "Out at home, 28 December", ">Heat</a>", "No home rel"]
    places = [top.index(part) for part in order]
    assert places == sorted(places)
    assert top.count(f">{SHOWTIMES_LABEL}<") == text.count(f">{SHOWTIMES_LABEL}<") == 2
    mock_client.upcoming.return_value.releases = []
    assert "In cinemas now" in (await logged_in.get("/following")).text


@pytest.mark.parametrize(
    ("known", "text"),
    [
        ({"awaited_season": 3, "last_episode_on": TODAY}, "Season 3 announced"),
        ({"awaited_season": 2, "is_rest_of_season": True}, "More of season 2 to come"),
        (
            {"last_episode_on": date(2025, 7, 26)},
            "No new season announced. Last episode 26 July 2025",
        ),
        ({}, "No season announced"),
        ({"media_type": MediaType.MOVIE}, "No release date announced"),
        ({"is_read": False}, "Dates not read yet"),
    ],
)
def test_a_title_without_a_date_says_what_it_waits_for(known, text):
    title = {"tmdb_id": 9, "media_type": MediaType.SHOW, "title": "Severance", "is_read": True}
    assert releases.awaited(UndatedTitle(**(title | known))) == text


async def test_cancelled_and_ended_shows_have_their_own_section(logged_in, mock_client):
    over = [
        EndedTitle(tmdb_id=n, media_type=MediaType.SHOW, title=title, ending=ending)
        for n, title, ending in (
            (7, "Stick", TitleEnding.CANCELLED),
            (8, "Dark", TitleEnding.ENDED),
        )
    ]
    mock_client.upcoming = AsyncMock(
        return_value=UpcomingResponse(releases=[], undated=[], ended=over)
    )
    text = (await logged_in.get("/following?tab=upcoming")).text
    order = [UPCOMING_ENDED_LABEL, ">Stick</a>", ">Cancelled<", ">Dark</a>", ">Ended<"]
    places = [text.index(part) for part in order]
    assert places == sorted(places)
    assert "Nothing is on its way" not in text


async def test_without_dates_all_titles_opens_first(logged_in, mock_client):
    mock_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[]))
    mock_client.get_settings = AsyncMock(return_value=None)
    mock_client.upcoming = _upcoming()
    await logged_in.get("/following")
    mock_client.list_watchlist.assert_awaited_once()
    text = (await logged_in.get("/following?tab=upcoming")).text
    assert "Nothing is on its way" in text
    mock_client.upcoming = AsyncMock(return_value=None)
    assert (
        "Could not load the release dates" in (await logged_in.get("/following?tab=upcoming")).text
    )


def test_a_card_keeps_its_level_through_a_form() -> None:
    from medialab_web.format import card_vals
    from medialab_web.schemas.discover import CardItem

    item = CardItem(
        tmdb_id=1,
        media_type=MediaType.MOVIE,
        title="Dune",
        on_watchlist=True,
        watchlist_kind=WatchlistKind.FOLLOWING,
        follow_level=FollowLevel.UPDATES,
    )
    assert CardItem.model_validate(card_vals(item)).followed_level is FollowLevel.UPDATES
    stopped = CardItem.model_validate(card_vals(item.as_listed(None)))
    assert stopped.followed_level is None and stopped.follow_level is None
