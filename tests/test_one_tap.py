"""Add to Library with one tap: nothing opens, and it can be taken back."""

import json
import re
from html import unescape
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import CancelResult, ExistingCopy, MediaType, QuickAddResult

from medialab_web.constants import (
    ADD_LABEL,
    COMING_UP_LABEL,
    COPY_IN_LIBRARY_CODE,
    KEEP_BOTH_LABEL,
    NOT_KEPT_TEXT,
    NOT_UNDONE_TEXT,
    QUICK_ADD_PATH,
    REPLACE_LABEL,
    UNDO_LABEL,
)
from medialab_web.schemas.errors import GatewayError

EPISODE = {"media_type": "show", "tmdb_id": 1, "season": 2, "episode": 5, "name": "S02E05"}
MOVIE = {"media_type": "movie", "tmdb_id": 1, "season": "", "episode": "", "name": "Dune"}
MAGNET = "magnet:?xt=urn:btih:abc"
IN_LIBRARY = GatewayError(
    status="error", code=COPY_IN_LIBRARY_CODE, detail="It is there: 720p, 2.0 GB.", status_code=409
)
ADDED = QuickAddResult(can_undo=True)
REFUSED = IN_LIBRARY.model_copy(update={"code": "X"})


def _posts(html: str, path: str) -> list[dict]:
    return [
        json.loads(unescape(vals))
        for vals in re.findall(rf"hx-post=\"{path}\" hx-vals='([^']*)'", html)
    ]


@pytest.mark.parametrize(
    ("form", "asked"),
    [(EPISODE, (MediaType.SHOW, 1, 2, 5)), (MOVIE, (MediaType.MOVIE, 1, None, None))],
)
async def test_the_badge_takes_the_place_of_the_button(logged_in, mock_client, form, asked):
    mock_client.add_to_library = AsyncMock(return_value=ADDED)
    response = await logged_in.post(QUICK_ADD_PATH, data=form)
    mock_client.add_to_library.assert_awaited_once_with(*asked)
    text = response.text
    assert response.status_code == 200 and "<dialog" not in text and ADD_LABEL not in text
    place = f"/coming-up#coming-{form['media_type']}-1"
    # The focus of the button goes to what has its id.
    pressed = f"add-{form['media_type']}-1-{form['season']}-{form['episode']}"
    assert f'id="{pressed}" href="{place}">' in text and COMING_UP_LABEL in text
    assert UNDO_LABEL in text and f'hx-delete="{QUICK_ADD_PATH}"' in text


async def test_what_was_there_before_offers_no_undo(logged_in, mock_client):
    mock_client.add_to_library = AsyncMock(return_value=QuickAddResult())
    text = (await logged_in.post(QUICK_ADD_PATH, data=MOVIE)).text
    assert COMING_UP_LABEL in text and UNDO_LABEL not in text and ADD_LABEL not in text


async def test_what_could_not_be_kept_brings_the_button_back(logged_in, mock_client):
    mock_client.add_to_library = AsyncMock(return_value=None)
    response = await logged_in.post(QUICK_ADD_PATH, data=EPISODE)
    assert response.status_code == 502
    assert NOT_KEPT_TEXT in response.text and _posts(response.text, QUICK_ADD_PATH) == [EPISODE]


@pytest.mark.parametrize(
    ("result", "text"),
    [
        (CancelResult(is_removed=True, downloads=0), ADD_LABEL),
        (CancelResult(is_removed=False, downloads=2), ADD_LABEL),
        (CancelResult(), NOT_UNDONE_TEXT),
        (REFUSED, NOT_UNDONE_TEXT),
        (None, NOT_UNDONE_TEXT),
    ],
)
async def test_undo(logged_in, mock_client, result, text):
    mock_client.undo_add = AsyncMock(return_value=result)
    answer = (await logged_in.delete(QUICK_ADD_PATH, params=EPISODE)).text
    mock_client.undo_add.assert_awaited_once_with(MediaType.SHOW, 1, 2, 5)
    assert text in answer and (ADD_LABEL in answer) == (text == ADD_LABEL)


async def test_the_button_of_a_row_and_of_its_open_card_differ(logged_in, mock_client):
    mock_client.add_to_library = AsyncMock(return_value=ADDED)
    row = (await logged_in.post(QUICK_ADD_PATH, data=MOVIE)).text
    card = (await logged_in.post(QUICK_ADD_PATH, data=MOVIE | {"name": ""})).text
    assert re.findall(r' id="([^"]*)"', row) != re.findall(r' id="([^"]*)"', card)


@pytest.mark.parametrize("method", ["POST", "DELETE"])
async def test_adding_needs_a_login(client, method):
    assert (await client.request(method, QUICK_ADD_PATH)).status_code == 303


@pytest.mark.parametrize("scope", [{"season": "x"}, {"season": "1", "episode": "1.5"}])
async def test_a_scope_that_is_not_a_number_is_refused(logged_in, mock_client, scope):
    assert (await logged_in.post(QUICK_ADD_PATH, data=EPISODE | scope)).status_code == 422
    form = EPISODE | {"source_url": MAGNET, "file_name": "x"} | scope
    assert (await logged_in.post("/downloads", data=form)).status_code == 422


async def test_a_picked_torrent_asks_about_the_copy_in_the_library(logged_in, mock_client):
    mock_client.download = AsyncMock(return_value=IN_LIBRARY)
    form = {"source_url": MAGNET, "media_type": "movie", "tmdb_id": 1, "file_name": "Dune"}
    text = (await logged_in.post("/downloads", data=form)).text
    assert mock_client.download.await_args.kwargs["existing"] is ExistingCopy.ASK
    assert KEEP_BOTH_LABEL in text and REPLACE_LABEL in text
    assert text.count('hx-disabled-elt="closest fieldset"') == text.count("hx-post=")
    assert [a["existing"] for a in _posts(text, "/downloads")] == ["replace", "keep"]
    await logged_in.post("/downloads", data=form | {"existing": "keep"})
    assert mock_client.download.await_args.kwargs["existing"] is ExistingCopy.KEEP


async def test_a_known_release_says_so(logged_in, mock_client):
    refused = REFUSED.model_copy(update={"code": "ALREADY_DOWNLOADED", "detail": "Has it."})
    mock_client.download = AsyncMock(return_value=refused)
    form = MOVIE | {"source_url": MAGNET, "file_name": "Dune"}
    assert "Has it." in (await logged_in.post("/downloads", data=form)).text
