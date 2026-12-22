"""Outcomes and failures open in the page's dialog, never over the pressed element."""

from unittest.mock import AsyncMock

import pytest

from medialab_web.constants import (
    ACTION_FAILED_TITLE,
    CHANGE_SAVED_NOT_SHOWN_MESSAGE,
    CONFIRM_DIALOG_ID,
    DIALOG_SLOT_ID,
    GO_TO_JOBS_LABEL,
    REDO_STARTED_TITLE,
    WATCHLIST_PARTIAL_PATH,
)
from medialab_web.schemas.downloads import DownloadResponse
from medialab_web.schemas.jobs import JobsResponse
from tests.conftest import make_job

RETARGET = "HX-Retarget"
REDO_FORM = {
    "source_url": "magnet:?xt=urn:btih:abc",
    "media_type": "movie",
    "tmdb_id": "1",
    "file_name": "Dune.2021-GRP",
}


def _opens_dialog(response) -> bool:
    return response.headers.get(RETARGET) == f"#{DIALOG_SLOT_ID}" and "<dialog" in response.text


@pytest.mark.parametrize(
    ("method", "path", "client_call"),
    [
        ("POST", "/jobs/j1/retry", "retry_job"),
        ("POST", "/jobs/j1/dismiss", "dismiss_job"),
        ("DELETE", "/jobs/j1", "delete_job"),
        ("GET", "/jobs/j1/plan", "deletion_plan"),
        ("POST", "/transfers/stop-seeding", "stop_seeding"),
        ("DELETE", "/search/cache", "clear_search_cache"),
        ("DELETE", "/settings/gateway/key", "reset_setting"),
    ],
)
async def test_a_failed_action_opens_the_dialog(logged_in, mock_client, method, path, client_call):
    setattr(mock_client, client_call, AsyncMock(return_value=None))
    response = await logged_in.request(method, path)
    assert response.status_code == 502
    assert _opens_dialog(response) and ACTION_FAILED_TITLE in response.text


async def test_a_jobs_table_that_cannot_load_stays_in_place(logged_in, mock_client):
    mock_client.list_jobs = AsyncMock(return_value=None)
    response = await logged_in.get("/partials/jobs")
    assert RETARGET not in response.headers and "<dialog" not in response.text


async def test_redo_opens_the_dialog_and_clears_the_torrent_step(logged_in, mock_client):
    mock_client.redo = AsyncMock(
        return_value=DownloadResponse(status="success", job=make_job("DOWNLOAD_SUBMITTED", "j9"))
    )
    mock_client.list_jobs = AsyncMock(return_value=JobsResponse(status="success", jobs=[]))
    response = await logged_in.post("/partials/jobs/j1/redo", data=REDO_FORM)
    assert _opens_dialog(response)
    assert REDO_STARTED_TITLE in response.text and GO_TO_JOBS_LABEL in response.text
    assert '<div id="stage" hx-swap-oob="innerHTML"></div>' in response.text


async def test_a_failed_redo_keeps_the_torrent_list(logged_in, mock_client):
    mock_client.redo = AsyncMock(return_value=None)
    response = await logged_in.post("/partials/jobs/j1/redo", data=REDO_FORM)
    assert _opens_dialog(response) and 'id="stage"' not in response.text


async def test_every_page_asks_its_questions_in_the_page(logged_in):
    text = (await logged_in.get("/search")).text
    assert f'<dialog id="{CONFIRM_DIALOG_ID}"' in text and "htmx:confirm" in text


async def test_a_saved_change_that_cannot_be_shown_keeps_the_list(logged_in, mock_client):
    mock_client.retry_episode = AsyncMock(return_value=True)
    mock_client.watchlist_episodes = AsyncMock(return_value=None)
    response = await logged_in.delete(f"{WATCHLIST_PARTIAL_PATH}/7/episodes/1/2/submission")
    assert _opens_dialog(response) and CHANGE_SAVED_NOT_SHOWN_MESSAGE in response.text
