"""Tidy names: the preview, starting a run, its progress, continue and undo."""

import re
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    MediaType,
    TidyMove,
    TidyPreview,
    TidyProgress,
    TidyRun,
    TidyRunRequest,
    TidyRunResponse,
    TidyState,
    TidyTitle,
)

from medialab_web.schemas.errors import GatewayError

DUNE_ID, HEAT_ID, LOST_ID = "a" * 32, "b" * 32, "c" * 32
DUNE = TidyTitle(
    item_ids=[DUNE_ID, "d" * 32], media_type=MediaType.MOVIE, title="Dune", tmdb_id=1,
    old_folders=["Dune.<2021>", "Dune (2021)"], new_folder="Dune (2021) [tmdbid-1]",
    moves=[TidyMove(old="Dune.<2021>/a.mkv", new="Dune (2021) [tmdbid-1]/b.mkv")],
    notes=["One stays"], fingerprint="f-dune",
)  # fmt: skip
HEAT = TidyTitle(
    item_ids=[HEAT_ID], media_type=MediaType.MOVIE, title="Heat", tmdb_id=2,
    old_folders=["Heat"], new_folder="Heat (1995) [tmdbid-2]",
    moves=[TidyMove(old="Heat", new="Heat (1995) [tmdbid-2]")], fingerprint="f-heat",
)  # fmt: skip
LOST = TidyTitle(
    item_ids=[LOST_ID], media_type=MediaType.MOVIE, title="Lost", left_alone="no match"
)
REFUSED = GatewayError(status="error", code="INVALID_INPUT", detail="It changed.", status_code=409)


def _run(*states, running=False, undoing=False, stopped=""):
    return TidyRun(
        id=1, started_at=datetime(2026, 12, 22, tzinfo=UTC), running=running, undoing=undoing,
        stopped=stopped,
        titles=[TidyProgress(title=t, state=s) for t, s in zip((DUNE, HEAT), states, strict=False)],
    )  # fmt: skip


@pytest.fixture(autouse=True)
def gateway(mock_client):
    mock_client.tidy_preview = AsyncMock(
        return_value=TidyPreview(titles=[DUNE, HEAT, LOST], tidy_count=4)
    )
    mock_client.tidy_run = AsyncMock(return_value=TidyRunResponse())
    for action in ("start_tidy", "continue_tidy", "undo_tidy"):
        setattr(mock_client, action, AsyncMock(return_value=_run(TidyState.WAITING, running=True)))
    return mock_client


def _last(gateway, *states, **kwargs):
    gateway.tidy_run.return_value = TidyRunResponse(run=_run(*states, **kwargs))


async def test_the_preview_lists_every_change_and_reason(logged_in):
    page = (await logged_in.get("/library/tidy")).text
    plain = page.replace("<wbr>", "")
    assert "Dune.&lt;2021&gt;/a.mkv" in plain and "Dune (2021) [tmdbid-1]/b.mkv" in plain
    assert "2 copies joined" in page and "One stays" in plain
    assert "<strong>Lost</strong>: no match" in page
    assert "4 titles already right" in page
    assert set(re.findall(r'value="(f-\w+)"', page)) == {"f-dune", "f-heat"}


async def test_one_title_on_its_own(logged_in):
    page = (await logged_in.get(f"/library/tidy?item_id={HEAT_ID}")).text
    assert "f-heat" in page and "f-dune" not in page and "Lost" not in page
    page = (await logged_in.get(f"/library/tidy?item_id={'e' * 32}")).text
    assert "This title already has the right names." in page


async def test_the_library_leads_to_it(logged_in, gateway):
    gateway.list_library = AsyncMock(return_value=None)
    assert 'href="/library/tidy"' in (await logged_in.get("/library")).text


async def test_start_sends_what_was_ticked(logged_in, gateway):
    response = await logged_in.post("/library/tidy", data={"fingerprints": "f-dune f-heat"})
    assert response.headers["HX-Refresh"] == "true"
    gateway.start_tidy.assert_awaited_once_with(TidyRunRequest(fingerprints=["f-dune", "f-heat"]))


async def test_start_with_nothing_ticked(logged_in, gateway):
    response = await logged_in.post("/library/tidy", data={"fingerprints": ""})
    assert "Tick at least one title" in response.text
    gateway.start_tidy.assert_not_awaited()


@pytest.mark.parametrize(
    "path, action",
    [
        ("/library/tidy", "start_tidy"),
        ("/library/tidy/continue", "continue_tidy"),
        ("/library/tidy/undo", "undo_tidy"),
    ],
)
@pytest.mark.parametrize("result, text", [(REFUSED, "It changed."), (None, "did not answer")])
async def test_a_refusal_is_said(logged_in, gateway, path, action, result, text):
    getattr(gateway, action).return_value = result
    response = await logged_in.post(path, data={"fingerprints": "f"})
    assert text in response.text and "HX-Refresh" not in response.headers


async def test_a_running_run_shows_progress_only(logged_in, gateway):
    _last(gateway, TidyState.DONE, TidyState.CHECKING, running=True)
    page = (await logged_in.get("/library/tidy")).text
    assert "1 of 2 titles handled" in page and 'hx-get="/partials/tidy"' in page
    assert "tidy-list" not in page and ">Undo<" not in page
    gateway.tidy_preview.assert_not_awaited()
    assert "1 of 2" in (await logged_in.get("/partials/tidy")).text


async def test_the_page_reloads_once_the_run_is_over(logged_in, gateway):
    _last(gateway, TidyState.DONE)
    assert (await logged_in.get("/partials/tidy")).headers["HX-Refresh"] == "true"
    gateway.tidy_run.return_value = None
    assert (await logged_in.get("/partials/tidy")).status_code == 204


@pytest.mark.parametrize(
    "states, kwargs, buttons, preview",
    [
        ((TidyState.DONE, TidyState.SKIPPED), {}, {"undo"}, True),
        ((TidyState.CHECKING, TidyState.WAITING), {"stopped": "No"}, {"continue", "undo"}, False),
        ((TidyState.DONE, TidyState.WAITING), {}, {"continue", "undo"}, True),
        ((TidyState.UNDONE, TidyState.DONE), {"undoing": True}, {"continue"}, True),
        ((TidyState.UNDONE, TidyState.UNDONE), {"undoing": True}, set(), True),
        ((TidyState.UNDONE, TidyState.WAITING), {"undoing": True}, set(), True),
        ((TidyState.SKIPPED,), {}, set(), True),
    ],
)
async def test_what_a_run_that_is_over_offers(logged_in, gateway, states, kwargs, buttons, preview):
    _last(gateway, *states, **kwargs)
    page = (await logged_in.get("/library/tidy")).text
    assert set(re.findall(r'hx-post="/library/tidy/(\w+)"', page)) == buttons
    assert ('id="tidy-list"' in page) is preview


async def test_a_preview_that_fails_says_why(logged_in, gateway):
    gateway.tidy_preview.return_value = REFUSED
    assert "It changed." in (await logged_in.get("/library/tidy")).text
    gateway.tidy_preview.return_value = None
    assert "not reachable" in (await logged_in.get("/library/tidy")).text


async def test_the_page_needs_a_session(client):
    assert (await client.get("/library/tidy")).status_code != 200
