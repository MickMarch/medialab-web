"""The Messages section of Settings and the banner that points at it."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import httpx
import pytest
from medialab_contracts import (
    NoticeDetail,
    NoticesResponse,
    NoticeState,
    NoticeView,
    NoticeWarning,
)

from medialab_web.client import OrchestratorClient
from medialab_web.constants import GATEWAY_DOWN_TEXT, NOTICE_WARNING_TEXT
from medialab_web.constants import MESSAGES_PARTIAL_PATH as MESSAGES

RECIPIENT = "100000000000004321"
POLLING = 'hx-trigger="every'


def _message(state: NoticeState, **fields) -> NoticeView:
    base = {
        "id": 7,
        "recipient_id": RECIPIENT,
        "content": "Stick Season 2 Episode 3 available",
        "state": state,
        "created_at": datetime(2026, 12, 22, 18, 5, tzinfo=UTC),
        "attempts": 1,
    }
    return NoticeView(**{**base, **fields})


def _messages(*notices: NoticeView, recipients: int = 1, warnings=()) -> AsyncMock:
    return AsyncMock(
        return_value=NoticesResponse(
            detail=NoticeDetail.DISCREET,
            recipients=recipients,
            notices=list(notices),
            warnings=list(warnings),
        )
    )


async def test_settings_loads_the_section_on_its_own(logged_in, mock_client):
    mock_client.get_settings = AsyncMock(return_value=None)
    assert (
        f'hx-get="{MESSAGES}" hx-trigger="load, '
        in (await logged_in.get("/settings?group=discord")).text
    )


async def test_nobody_signed_up_says_how(logged_in, mock_client):
    mock_client.get_notices = _messages(recipients=0)
    text = (await logged_in.get(MESSAGES)).text
    assert "<code>messages on</code>" in text
    assert "Send test message" not in text


async def test_sent(logged_in, mock_client):
    sent_at = datetime(2026, 12, 22, 18, 6, tzinfo=UTC)
    mock_client.get_notices = _messages(_message(NoticeState.SENT, sent_at=sent_at))
    text = (await logged_in.get(MESSAGES)).text
    assert "Sent</span>" in text and "2026-12-22 18:06" in text and "ending 4321" in text
    assert RECIPIENT not in text
    assert "Send again" not in text and POLLING not in text


async def test_waiting_reloads_and_gives_the_reason(logged_in, mock_client):
    mock_client.get_notices = _messages(
        _message(NoticeState.WAITING, attempts=3, last_error="Discord could not be reached.")
    )
    text = (await logged_in.get(MESSAGES)).text
    assert "Waiting</span>" in text and POLLING in text
    assert "Discord could not be reached. Tried 3 times." in text


async def test_failed_offers_send_again_and_stop(logged_in, mock_client):
    mock_client.get_notices = _messages(
        _message(NoticeState.FAILED, last_error="Blocked."), warnings=[NoticeWarning.FAILED]
    )
    text = (await logged_in.get(MESSAGES)).text
    assert f'hx-post="{MESSAGES}/7/retry"' in text and "Blocked." in text
    assert f'hx-delete="{MESSAGES}/recipients/{RECIPIENT}"' in text
    assert NOTICE_WARNING_TEXT[NoticeWarning.FAILED] in text


async def test_gateway_down(logged_in, mock_client):
    mock_client.get_notices = AsyncMock(return_value=None)
    text = (await logged_in.get(MESSAGES)).text
    assert "Could not load messages" in text and POLLING in text


@pytest.mark.parametrize(
    ("method", "path", "action", "args"),
    [
        ("POST", "/test", "send_test_notice", ()),
        ("POST", "/7/retry", "retry_notice", (7,)),
        ("DELETE", f"/recipients/{RECIPIENT}", "stop_notices_for", (RECIPIENT,)),
    ],
)
async def test_actions_show_the_new_list_or_say_they_failed(
    logged_in, mock_client, method, path, action, args
):
    mock_client.get_notices = _messages(_message(NoticeState.WAITING))
    call = AsyncMock(return_value=True)
    setattr(mock_client, action, call)
    done = await logged_in.request(method, MESSAGES + path)
    call.assert_awaited_once_with(*args)
    assert "Waiting</span>" in done.text
    call.return_value = False
    refused = await logged_in.request(method, MESSAGES + path)
    assert refused.status_code == 502 and "nothing was changed" in refused.text


@pytest.mark.parametrize("warning", list(NoticeWarning))
async def test_banner(logged_in, mock_client, warning):
    healthy = mock_client.health.return_value
    assert "banner" not in (await logged_in.get("/partials/credentials")).text
    mock_client.health.return_value = healthy.model_copy(update={"notice_warnings": [warning]})
    text = (await logged_in.get("/partials/credentials")).text
    assert NOTICE_WARNING_TEXT[warning] in text
    assert 'href="/settings?group=discord#messages"' in text


async def test_banner_says_when_nothing_can_be_checked(logged_in, mock_client):
    mock_client.health = AsyncMock(return_value=None)
    assert GATEWAY_DOWN_TEXT in (await logged_in.get("/partials/credentials")).text


async def test_a_session_that_ends_while_reloading_opens_the_login_page(client):
    response = await client.get(MESSAGES, headers={"HX-Request": "true"})
    assert (response.status_code, response.headers["HX-Redirect"]) == (200, "/login")
    assert response.text == ""


async def test_signed_out_sees_nothing(client):
    assert (await client.get(MESSAGES)).status_code == 303


async def test_client_calls():
    client = OrchestratorClient(base_url="http://gateway", api_key="k")
    client._http.post = AsyncMock(return_value=httpx.Response(204))
    client._http.delete = AsyncMock(return_value=httpx.Response(204))
    assert await client.send_test_notice() and await client.retry_notice(7)
    assert await client.stop_notices_for(RECIPIENT)
    assert client._http.post.await_args.args[0].endswith("/notices/7/retry")
    assert client._http.delete.await_args.args[0].endswith(f"/recipients/{RECIPIENT}")
    client._http.post.side_effect = httpx.ConnectError("down")
    assert await client.send_test_notice() is False
