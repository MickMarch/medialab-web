"""One-tap Download: started, offered, asked about, or nothing found."""

import json
import re
from html import unescape
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    BestDownloadResult,
    DownloadOffer,
    ExistingCopy,
    FollowLevel,
    MediaType,
    WatchlistKind,
)

from medialab_web.constants import (
    ADDING_LABEL,
    CHOOSE_FROM_LIST_LABEL,
    COPY_IN_LIBRARY_CODE,
    KEEP_BOTH_LABEL,
    OFFER_REPLACES_TEXT,
    REPLACE_LABEL,
    WHOLE_SERIES_MESSAGE,
)
from medialab_web.format import job_url
from medialab_web.schemas.errors import GatewayError
from tests.test_watchlist_page import _movie

BEST = "/downloads/best"
MOVIE = {"media_type": "movie", "tmdb_id": 1, "title": "Dune", "year": "2021"}
MAGNET = "magnet:?xt=urn:btih:abc"
OFFER = DownloadOffer(
    release_name="Dune.720p", source_url=MAGNET, resolution="720p", size_bytes=3 << 30, seeders=9
)
IN_LIBRARY = GatewayError(
    status="error", code=COPY_IN_LIBRARY_CODE, detail="It is there: 720p, 2.0 GB.", status_code=409
)


def _posts(html: str, path: str) -> list[dict]:
    return [
        json.loads(unescape(vals))
        for vals in re.findall(rf"hx-post=\"{path}\" hx-vals='([^']*)'", html)
    ]


def _best(mock_client, result) -> AsyncMock:
    mock_client.download_best = AsyncMock(return_value=result)
    return mock_client.download_best


async def test_a_started_download_links_to_its_job(logged_in, mock_client):
    best = _best(
        mock_client, BestDownloadResult(resolution="1080p", job_id="j1", release_name="Dune.1080p")
    )
    text = (await logged_in.post(BEST, data=MOVIE)).text
    assert f'href="{job_url("j1")}"' in text and "Dune (2021)" in text
    request = best.await_args.args[0]
    assert (request.tmdb_id, request.year, request.existing) == (1, 2021, ExistingCopy.ASK)


async def test_a_lower_resolution_is_only_offered(logged_in, mock_client):
    _best(mock_client, BestDownloadResult(resolution="1080p", offer=OFFER))
    mock_client.download = AsyncMock()
    text = (await logged_in.post(BEST, data=MOVIE)).text
    assert "No 1080p found" in text and "Best available: 720p, 3.00 GB." in text
    assert "Add 720p" in text and CHOOSE_FROM_LIST_LABEL in text
    mock_client.download.assert_not_awaited()
    assert _posts(text, "/downloads") == [
        {
            "media_type": "movie",
            "tmdb_id": 1,
            "source_url": MAGNET,
            "file_name": "Dune.720p",
            "existing": "ask",
        }
    ]


async def test_an_answer_about_the_copy_is_kept_for_the_offer(logged_in, mock_client):
    _best(mock_client, BestDownloadResult(resolution="1080p", offer=OFFER))
    text = (await logged_in.post(BEST, data=MOVIE | {"existing": "replace"})).text
    assert _posts(text, "/downloads")[0]["existing"] == "replace"
    assert OFFER_REPLACES_TEXT in text
    text = (await logged_in.post(BEST, data=MOVIE)).text
    assert OFFER_REPLACES_TEXT not in text


async def test_nothing_found_offers_the_list(logged_in, mock_client):
    _best(mock_client, BestDownloadResult(resolution="1080p"))
    text = (await logged_in.post(BEST, data=MOVIE)).text
    assert "Nothing found" in text and CHOOSE_FROM_LIST_LABEL in text
    assert 'hx-post="/downloads' not in text


async def test_a_copy_in_the_library_asks(logged_in, mock_client):
    _best(mock_client, IN_LIBRARY)
    text = (await logged_in.post(BEST, data=MOVIE)).text
    assert IN_LIBRARY.detail in text
    assert KEEP_BOTH_LABEL in text and REPLACE_LABEL in text
    answers = _posts(text, BEST)
    assert [answer["existing"] for answer in answers] == ["replace", "keep"]
    assert all(answer["title"] == "Dune" and answer["year"] == "2021" for answer in answers)


async def test_a_picked_torrent_asks_too(logged_in, mock_client):
    mock_client.download = AsyncMock(return_value=IN_LIBRARY)
    form = {"source_url": MAGNET, "media_type": "movie", "tmdb_id": 1, "file_name": "Dune"}
    text = (await logged_in.post("/downloads", data=form)).text
    assert mock_client.download.await_args.kwargs["existing"] is ExistingCopy.ASK
    assert [a["existing"] for a in _posts(text, "/downloads")] == ["replace", "keep"]
    await logged_in.post("/downloads", data=form | {"existing": "keep"})
    assert mock_client.download.await_args.kwargs["existing"] is ExistingCopy.KEEP


async def test_a_show_needs_a_season(logged_in, mock_client):
    best = _best(mock_client, BestDownloadResult(resolution="1080p"))
    show = MOVIE | {"media_type": "show", "season": "all"}
    response = await logged_in.post(BEST, data=show)
    assert response.status_code == 422 and WHOLE_SERIES_MESSAGE in response.text
    best.assert_not_awaited()
    await logged_in.post(BEST, data=show | {"season": "2", "episode": "5"})
    request = best.await_args.args[0]
    assert (request.media_type, request.season, request.episode) == (MediaType.SHOW, 2, 5)


@pytest.mark.parametrize("result", [None, IN_LIBRARY.model_copy(update={"code": "X"})])
async def test_a_failure_says_nothing_was_started(logged_in, mock_client, result):
    _best(mock_client, result)
    response = await logged_in.post(BEST, data=MOVIE)
    assert response.status_code == 502 and "nothing was started" in response.text


@pytest.mark.parametrize("path", [BEST, "/downloads"])
async def test_a_known_release_says_so(logged_in, mock_client, path):
    refused = IN_LIBRARY.model_copy(update={"code": "ALREADY_DOWNLOADED", "detail": "Has it."})
    mock_client.download_best = AsyncMock(return_value=refused)
    mock_client.download = AsyncMock(return_value=refused)
    form = MOVIE | {"source_url": MAGNET, "file_name": "Dune"}
    text = (await logged_in.post(path, data=form)).text
    assert "Has it." in text


async def test_best_download_requires_login(client):
    assert (await client.post(BEST, data=MOVIE)).status_code == 303


async def test_a_movie_that_is_not_out_yet_is_added_when_it_is(logged_in, mock_client):
    _best(mock_client, BestDownloadResult(resolution="1080p", not_out_yet=True))
    listed = _movie().model_copy(update={"tmdb_id": 1})
    saved = listed.model_copy(update={"kind": WatchlistKind.SAVED})
    mock_client.add_to_watchlist = AsyncMock(return_value=saved)
    mock_client.follow_movie = AsyncMock(return_value=listed)
    text = (await logged_in.post(BEST, data=MOVIE)).text
    assert "Dune is on its way" in text and 'id="follow-movie-1" hx-swap-oob' in text
    assert mock_client.follow_movie.await_args.args[1].level is FollowLevel.DOWNLOAD
    mock_client.follow_movie = AsyncMock(return_value=None)
    mock_client.remove_from_watchlist = AsyncMock(return_value=True)
    assert (await logged_in.post(BEST, data=MOVIE)).status_code == 502


async def test_a_started_movie_shows_its_state_in_place_of_the_button(logged_in, mock_client):
    _best(mock_client, BestDownloadResult(resolution="1080p", job_id="j1", release_name="x"))
    text = (await logged_in.post(BEST, data=MOVIE)).text
    place = text.split('id="follow-movie-1" hx-swap-oob="innerHTML">')[1]
    assert f">{ADDING_LABEL}</p>" in place and BEST not in place


@pytest.mark.parametrize(
    "result", [IN_LIBRARY, BestDownloadResult(resolution="1080p", offer=OFFER)]
)
async def test_a_question_names_its_title_and_the_button_that_asked(logged_in, mock_client, result):
    _best(mock_client, result)
    show = MOVIE | {"media_type": "show", "season": "2", "episode": "5", "pair": "show-1-2-5"}
    text = (await logged_in.post(BEST, data=show)).text
    assert "Dune (2021) S02E05" in text and "show-1-2-5" in text
    assert text.count('hx-disabled-elt="closest fieldset"') == text.count("hx-post=")


@pytest.mark.parametrize("path", [BEST, "/downloads"])
@pytest.mark.parametrize("scope", [{"season": "x"}, {"season": "1", "episode": "1.5"}])
async def test_a_scope_that_is_not_a_number_is_refused(logged_in, mock_client, path, scope):
    form = MOVIE | {"media_type": "show", "source_url": MAGNET, "file_name": "x"} | scope
    assert (await logged_in.post(path, data=form)).status_code == 422


async def test_choose_from_list_opens_what_was_asked(logged_in, mock_client):
    _best(mock_client, BestDownloadResult(resolution="1080p"))
    show = MOVIE | {"media_type": "show", "season": "2", "pair": "scope-1"}
    text = (await logged_in.post(BEST, data=show)).text
    assert 'data-pair="scope-1" data-season="2" data-episode=""' in text
    assert 'data-title-url="/titles/show/1"' in text
