import json
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    EpisodeState,
    ExistingCopy,
    FollowStart,
    FollowStartMode,
    FollowState,
    MediaType,
    PosterSize,
    Season,
    ShowBrowseResponse,
    TitleDetail,
    WatchlistKind,
    WatchlistResponse,
    poster_url,
    still_url,
)

from medialab_web.constants import (
    ADD_LABEL,
    ADD_SHOW_PARTIAL_PATH,
    BROWSE_LABEL,
    COMING_UP_LABEL,
    IGNORED_LABEL,
    IN_LIBRARY_LABEL,
    KEEP_ADDING_LABEL,
    OPEN_PAGE_LABEL,
    QUEUED_LABEL,
    RETRY_LABEL,
    SUBMITTED_LABEL,
    UNAIRED_LABEL,
    WANTED_LABEL,
    WHOLE_SERIES,
)
from medialab_web.schemas.downloads import DownloadResponse
from tests.conftest import make_job
from tests.test_discover_page import _saved

SHOW_ID = 1396
SHOW_PATH = f"/shows/{SHOW_ID}"
FOLLOWED_LIST = WatchlistResponse(
    items=[
        _saved(
            tmdb_id=SHOW_ID,
            media_type=MediaType.SHOW,
            kind=WatchlistKind.FOLLOWING,
            follow=FollowState(
                start=FollowStart(mode=FollowStartMode.BEGINNING),
                followed_at=datetime(2026, 12, 1, tzinfo=UTC),
            ),
        )
    ]
)
TORRENTS_PARTIAL = 'hx-get="/partials/search/torrents"'


def _episode(season: int, episode: int, **kw) -> EpisodeState:
    base = {
        "season": season,
        "episode": episode,
        "title": f"Episode {season}.{episode}",
        "air_date": date(2008, 1, 20),
        "overview": "Chemistry happens.",
        "still_path": f"/s{season}e{episode}.jpg",
        "aired": True,
    }
    return EpisodeState(**{**base, **kw})


def _show(**kw) -> ShowBrowseResponse:
    base = {
        "tmdb_id": SHOW_ID,
        "title": "Breaking Bad",
        "year": "2008",
        "poster_path": "/bb.jpg",
        "overview": "A chemistry teacher.",
        "status": "Ended",
        "seasons": [
            Season(season=1, name="Season 1", episode_count=2, air_date=date(2008, 1, 20)),
            Season(season=2, name="Season 2", episode_count=1, air_date=date(2009, 3, 8)),
        ],
        "episodes": [_episode(1, 1), _episode(1, 2), _episode(2, 1)],
    }
    return ShowBrowseResponse(**{**base, **kw})


def _buttons_vals(html: str) -> list[dict]:
    """The hx-vals of every Choose button, in document order."""
    vals = []
    position = 0
    while True:
        start = html.find(TORRENTS_PARTIAL, position)
        if start < 0:
            return vals
        end = html.index(">", start)
        tag = html[start:end]
        raw = tag.split("hx-vals='", 1)[1].split("'", 1)[0]
        vals.append(json.loads(raw))
        position = end


@pytest.fixture
def show_client(mock_client):
    mock_client.browse_show = AsyncMock(return_value=_show())
    return mock_client


# --- page ---


async def test_show_page_renders_header_and_seasons(logged_in, show_client):
    response = await logged_in.get(SHOW_PATH)
    assert response.status_code == 200
    text = response.text
    assert "Breaking Bad" in text and "2008" in text and "Ended" in text
    assert "A chemistry teacher." in text
    assert f'src="{poster_url("/bb.jpg", PosterSize.GRID)}"' in text
    assert "Season 1" in text and "Season 2" in text
    assert "S01E01" in text and "S01E02" in text and "S02E01" in text
    assert "Episode 1.1" in text
    assert 'id="stage" class="download-slot"' in text
    assert 'id="searching"' in text and 'id="busy"' in text
    show_client.browse_show.assert_awaited_once_with(SHOW_ID)


async def test_show_page_opens_only_the_latest_season(logged_in, show_client):
    text = (await logged_in.get(SHOW_PATH)).text
    assert text.count('class="season"') == 2
    assert text.count("<details open") == 1
    latest = text.index("<details open")
    assert "Season 2" in text[latest : text.index("</summary>", latest)]


async def test_show_page_find_torrents_scopes(logged_in, show_client):
    vals = _buttons_vals((await logged_in.get(SHOW_PATH)).text)
    # season 1, its two episodes, season 2, its episode
    assert len(vals) == 5
    season_one, ep_one, ep_two, season_two, ep_three = vals
    common = {"tmdb_id": SHOW_ID, "title": "Breaking Bad", "year": "2008", "media_type": "show"}
    for entry in vals:
        assert {k: entry[k] for k in common} == common
    assert season_one["season"] == 1 and "episode" not in season_one
    assert season_two["season"] == 2 and "episode" not in season_two
    assert (ep_one["season"], ep_one["episode"]) == (1, 1)
    assert (ep_two["season"], ep_two["episode"]) == (1, 2)
    assert (ep_three["season"], ep_three["episode"]) == (2, 1)


async def test_show_page_buttons_target_the_stage_with_the_searching_indicator(
    logged_in, show_client
):
    text = (await logged_in.get(SHOW_PATH)).text
    assert text.count(TORRENTS_PARTIAL) == 5
    assert text.count('hx-target="#stage"') == 5
    # Download beside every Choose
    assert text.count('hx-post="/partials/quick-add"') == 5
    assert text.count('hx-indicator="#searching"') == 5


async def test_show_page_header_says_its_state_or_adds_it(logged_in, show_client):
    show_client.watchlist_episodes = AsyncMock(return_value=None)
    text = (await logged_in.get(SHOW_PATH)).text
    assert f'hx-get="{ADD_SHOW_PARTIAL_PATH}"' in text and "title-state" not in text
    show_client.browse_show.assert_awaited_once_with(SHOW_ID)
    show_client.watchlist_episodes.assert_not_awaited()
    show_client.browse_show = AsyncMock(
        return_value=_show(
            in_library=True, on_watchlist=True, watchlist_kind=WatchlistKind.FOLLOWING
        )
    )
    show_client.list_watchlist = AsyncMock(return_value=FOLLOWED_LIST)
    text = (await logged_in.get(SHOW_PATH)).text
    assert f">{IN_LIBRARY_LABEL}</p>" in text
    assert f">{ADD_LABEL}<" not in text.split('class="episodes-slot"')[0]
    assert KEEP_ADDING_LABEL in text


async def test_what_is_there_on_its_way_or_not_out_is_not_added_again(logged_in, show_client):
    show_client.browse_show = AsyncMock(
        return_value=_show(
            episodes=[
                _episode(1, 1, in_library=True),
                _episode(1, 2, queued_job_id="job-7"),
                _episode(1, 3, aired=False),
                _episode(1, 4, is_asked=True),
                _episode(2, 1, in_library=True),
            ]
        )
    )
    text = (await logged_in.get(SHOW_PATH)).text
    assert text.count('hx-post="/partials/quick-add"') == 0
    assert len(_buttons_vals(text)) == 7
    assert text.count(f">{COMING_UP_LABEL}</a>") == 1


async def test_show_page_following_reads_the_watchlist_episodes(logged_in, show_client):
    show_client.list_watchlist = AsyncMock(return_value=FOLLOWED_LIST)
    show_client.browse_show = AsyncMock(
        return_value=_show(on_watchlist=True, watchlist_kind=WatchlistKind.FOLLOWING)
    )
    show_client.watchlist_episodes = AsyncMock(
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
    text = (await logged_in.get(SHOW_PATH)).text
    show_client.watchlist_episodes.assert_awaited_once_with(SHOW_ID)
    assert text.count(SUBMITTED_LABEL) == 1 and text.count(IGNORED_LABEL) == 1
    assert text.count(WANTED_LABEL) == 1
    assert text.count(f">{RETRY_LABEL}<") == 2
    assert f'hx-delete="/partials/watchlist/{SHOW_ID}/episodes/1/1/submission"' in text
    assert (
        f">{ADD_LABEL}<" not in text.split('class="episodes-slot"')[0] and KEEP_ADDING_LABEL in text
    )


async def test_show_page_not_following_hides_follow_badges(logged_in, show_client):
    show_client.browse_show = AsyncMock(
        return_value=_show(episodes=[_episode(1, 1, submitted="submitted", wanted=True)])
    )
    text = (await logged_in.get(SHOW_PATH)).text
    assert SUBMITTED_LABEL not in text and WANTED_LABEL not in text
    assert f">{RETRY_LABEL}<" not in text


async def test_show_page_episode_badges(logged_in, show_client):
    show_client.browse_show = AsyncMock(
        return_value=_show(
            episodes=[
                _episode(1, 1, in_library=True),
                _episode(1, 2, queued_job_id="job-7"),
                _episode(2, 1, aired=False, air_date=None),
            ]
        )
    )
    text = (await logged_in.get(SHOW_PATH)).text
    assert text.count(IN_LIBRARY_LABEL) == 1
    assert text.count(f">{QUEUED_LABEL}<") == 1
    assert text.count(UNAIRED_LABEL) == 1
    assert f'href="/coming-up#coming-show-{SHOW_ID}"' in text


async def test_show_page_episode_stills_are_lazy(logged_in, show_client):
    text = (await logged_in.get(SHOW_PATH)).text
    assert f'src="{still_url("/s1e1.jpg")}"' in text
    assert text.count('class="still"') == 3
    assert text.count('loading="lazy"') == 3


async def test_show_page_failure_is_friendly(logged_in, show_client):
    show_client.browse_show = AsyncMock(return_value=None)
    response = await logged_in.get(SHOW_PATH)
    assert response.status_code == 200
    assert "Could not load this show" in response.text
    assert 'href="/discover"' in response.text


async def test_show_page_requires_login(client):
    assert (await client.get(SHOW_PATH)).status_code == 303


# --- entry points ---


@pytest.mark.parametrize(("media_type", "links"), [(MediaType.SHOW, 1), (MediaType.MOVIE, 0)])
async def test_the_card_browses_episodes_of_shows_only(logged_in, mock_client, media_type, links):
    params = {"media_type": media_type.value, "tmdb_id": SHOW_ID, "title": "BB"}
    params |= {"vote_average": 8.0, "overview": ""}
    text = (await logged_in.get("/partials/discover/detail", params=params)).text
    assert text.count(BROWSE_LABEL) == links
    assert text.count(f'class="button" href="{SHOW_PATH}"') == links
    assert f">{OPEN_PAGE_LABEL}</a>" in text


async def test_job_row_title_links_to_show_page_for_shows(logged_in, mock_client):
    from medialab_web.schemas.jobs import JobsResponse

    mock_client.list_jobs = AsyncMock(
        return_value=JobsResponse(
            status="success",
            jobs=[
                make_job("DONE", "a"),
                make_job(
                    "DONE",
                    "b",
                    media_type=MediaType.SHOW,
                    tmdb_id=SHOW_ID,
                    resolved_title="Breaking Bad",
                    resolved_year=2008,
                    season=2,
                    episode=5,
                ),
            ],
        )
    )
    text = (await logged_in.get("/partials/jobs")).text
    assert text.count(f'href="{SHOW_PATH}"') == 1
    assert 'href="/shows/1"' not in text


# --- download scope ---


def _download_form(**kw) -> dict:
    return {
        "source_url": "magnet:?xt=urn:btih:abc",
        "media_type": "show",
        "tmdb_id": str(SHOW_ID),
        "file_name": "BB.S02E05-GRP",
        **kw,
    }


async def test_download_forwards_season_and_episode(logged_in, mock_client):
    mock_client.download = AsyncMock(
        return_value=DownloadResponse(status="success", job=make_job("DOWNLOAD_SUBMITTED", "j9"))
    )
    response = await logged_in.post("/downloads", data=_download_form(season="2", episode="5"))
    assert response.status_code == 200
    mock_client.download.assert_awaited_once_with(
        "magnet:?xt=urn:btih:abc",
        MediaType.SHOW,
        SHOW_ID,
        "BB.S02E05-GRP",
        season=2,
        episode=5,
        existing=ExistingCopy.ASK,
    )


async def test_download_forwards_season_only(logged_in, mock_client):
    mock_client.download = AsyncMock(
        return_value=DownloadResponse(status="success", job=make_job("DOWNLOAD_SUBMITTED", "j9"))
    )
    await logged_in.post("/downloads", data=_download_form(season="2"))
    mock_client.download.assert_awaited_once_with(
        "magnet:?xt=urn:btih:abc",
        MediaType.SHOW,
        SHOW_ID,
        "BB.S02E05-GRP",
        season=2,
        episode=None,
        existing=ExistingCopy.ASK,
    )


async def test_download_omits_scope_for_whole_series(logged_in, mock_client):
    mock_client.download = AsyncMock(
        return_value=DownloadResponse(status="success", job=make_job("DOWNLOAD_SUBMITTED", "j9"))
    )
    await logged_in.post("/downloads", data=_download_form(season=WHOLE_SERIES, episode="5"))
    mock_client.download.assert_awaited_once_with(
        "magnet:?xt=urn:btih:abc",
        MediaType.SHOW,
        SHOW_ID,
        "BB.S02E05-GRP",
        season=None,
        episode=None,
        existing=ExistingCopy.ASK,
    )


async def test_torrents_partial_carries_scope_into_the_download_form(logged_in, mock_client):
    from medialab_web.schemas.torrents import TorrentResult, TorrentSearchResponse

    mock_client.search_torrents = AsyncMock(
        return_value=TorrentSearchResponse(
            status="success",
            message="",
            data={
                "1080p": [
                    TorrentResult(
                        fileName="BB.S02E05",
                        fileUrl="magnet:?xt=urn:btih:abc",
                        nbSeeders=1,
                        nbLeechers=0,
                        fileSize=1,
                    )
                ]
            },
        )
    )
    params = {"tmdb_id": SHOW_ID, "title": "BB", "year": "2008", "media_type": "show"}
    text = (
        await logged_in.get(
            "/partials/search/torrents", params={**params, "season": "2", "episode": "5"}
        )
    ).text
    assert 'name="season" value="2"' in text and 'name="episode" value="5"' in text
    text = (await logged_in.get("/partials/search/torrents", params={**params, "season": "2"})).text
    assert 'name="season" value="2"' in text and 'name="episode"' not in text
    text = (
        await logged_in.get("/partials/search/torrents", params={**params, "season": WHOLE_SERIES})
    ).text
    assert 'name="season"' not in text and 'name="episode"' not in text


async def test_a_mapped_show_is_grouped_by_release_season(logged_in, show_client):
    show_client.browse_show = AsyncMock(
        return_value=_show(
            seasons=[Season(season=1, name="Season 1", episode_count=3)],
            episodes=[
                _episode(1, 1, release_season=1, release_episode=1),
                _episode(1, 2, release_season=2, release_episode=1),
                _episode(1, 3, release_season=2, release_episode=2),
            ],
        )
    )
    text = (await logged_in.get(SHOW_PATH)).text
    assert text.count('class="season-name">Season 2<') == 1
    assert "S01E02 · S02E01" in text
    assert '"season": 2' in text


@pytest.mark.parametrize(("country", "origin"), [("UK", "(UK, "), (None, "(")])
async def test_the_page_says_the_country_of_a_shared_name(logged_in, show_client, country, origin):
    show = _show()
    show_client.title_detail = AsyncMock(
        return_value=TitleDetail(
            media_type=MediaType.SHOW, tmdb_id=SHOW_ID, title=show.title, country=country
        )
    )
    text = (await logged_in.get(SHOW_PATH)).text
    assert f'<span class="muted">{origin}{show.year})</span>' in text
