"""Clean up: what is listed and ticked, removing it, and what went wrong."""

import re
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    Leftover,
    LeftoverKind,
    LeftoversRemoveRequest,
    LeftoversRemoveResult,
    LeftoversResponse,
)

from medialab_web.schemas.errors import GatewayError

PATH = "/library/leftovers"
OLD = Leftover(
    kind=LeftoverKind.FOLDER, name="Old <2000>", reason="No video", suggested=True,
    files=["Movies/Old <2000>/movie.nfo"], size_bytes=3, fingerprint="f-old",
)  # fmt: skip
SAMPLE = Leftover(
    kind=LeftoverKind.SAMPLE, name="Dune", reason="A sample", suggested=True,
    files=["Movies/Dune/Sample.mkv"], size_bytes=300 * 1024**2, fingerprint="f-sample",
)  # fmt: skip
ONLY = Leftover(
    kind=LeftoverKind.DOWNLOAD, name="Heat", reason="The only one", fingerprint="f-only"
)
REFUSED = GatewayError(status="error", code="INVALID_INPUT", detail="Drive away", status_code=409)


@pytest.fixture(autouse=True)
def gateway(mock_client):
    mock_client.leftovers = AsyncMock(return_value=LeftoversResponse(leftovers=[ONLY, SAMPLE, OLD]))
    mock_client.remove_leftovers = AsyncMock(
        return_value=LeftoversRemoveResult(removed=2, bytes_freed=300 * 1024**2 + 3)
    )
    return mock_client


async def test_lists_by_kind_and_ticks_only_what_is_safe(logged_in):
    page = (await logged_in.get(PATH)).text
    assert re.findall(r"<h2>(.*?)</h2>", page) == [
        "Folders without a video", "Sample videos", "Downloads never cleaned up",
    ]  # fmt: skip
    ticks = dict(re.findall(r'<input type="checkbox"( checked)? value="(f-\w+)"', page))
    assert re.findall(r'checkbox" checked value="(f-\w+)"', page) == ["f-old", "f-sample"]
    assert len(ticks) == 2 and "f-only" in page
    assert "Movies/Old &lt;2000&gt;/movie.nfo" in page.replace("<wbr>", "")
    assert "Delete 2 items, 300 MB? This is permanent." in page
    assert "under 1 MB" in page


async def test_a_reason_the_whole_group_shares_is_said_once(logged_in, gateway):
    other = SAMPLE.model_copy(update={"name": "Heat", "fingerprint": "f-2"})
    gateway.leftovers.return_value = LeftoversResponse(leftovers=[SAMPLE, other])
    assert (await logged_in.get(PATH)).text.count("A sample") == 1
    other.reason = "Another"
    page = (await logged_in.get(PATH)).text
    assert "A sample" in page and "Another" in page


async def test_nothing_ticked_cannot_be_sent(logged_in, gateway):
    gateway.leftovers.return_value = LeftoversResponse(leftovers=[ONLY])
    assert re.search(r'class="primary danger" disabled', (await logged_in.get(PATH)).text)
    response = await logged_in.post(PATH, data={"fingerprints": " "})
    assert response.status_code == 422
    gateway.remove_leftovers.assert_not_awaited()


async def test_the_library_leads_to_it(logged_in, gateway):
    gateway.list_library = AsyncMock(return_value=None)
    assert f'href="{PATH}"' in (await logged_in.get("/library")).text


async def test_nothing_left_over(logged_in, gateway):
    gateway.leftovers.return_value = LeftoversResponse(leftovers=[])
    page = (await logged_in.get(PATH)).text
    assert "Nothing is left over." in page and 'leftovers-form" hx-post' not in page


@pytest.mark.parametrize(("answer", "text"), [(REFUSED, "Drive away"), (None, "not reachable")])
async def test_a_list_that_cannot_be_made_says_why(logged_in, gateway, answer, text):
    gateway.leftovers.return_value = answer
    assert text in (await logged_in.get(PATH)).text


async def test_removing_shows_the_outcome_and_what_is_left(logged_in, gateway):
    gateway.leftovers.return_value = LeftoversResponse(leftovers=[ONLY])
    gateway.remove_leftovers.return_value = LeftoversRemoveResult(
        removed=1, bytes_freed=300 * 1024**2, problems=["<Old> in use"]
    )
    page = (await logged_in.post(PATH, data={"fingerprints": "f-old f-sample"})).text
    gateway.remove_leftovers.assert_awaited_once_with(
        LeftoversRemoveRequest(fingerprints=["f-old", "f-sample"])
    )
    assert "Removed 1 item, 300 MB freed." in page and "&lt;Old&gt; in use" in page
    assert "f-only" in page and "<html" not in page


@pytest.mark.parametrize(("answer", "text"), [(REFUSED, "Drive away"), (None, "did not answer")])
async def test_a_failed_removal_opens_a_dialog(logged_in, gateway, answer, text):
    gateway.remove_leftovers.return_value = answer
    response = await logged_in.post(PATH, data={"fingerprints": "f-old"})
    assert response.status_code == 502 and text in response.text
    assert response.headers["HX-Retarget"] == "#dialog-slot"


async def test_needs_a_login(client):
    assert (await client.get(PATH, follow_redirects=False)).status_code != 200
    assert (await client.post(PATH, follow_redirects=False)).status_code != 200
