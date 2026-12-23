"""The Discord people section of Settings."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import BotPeopleResponse, BotPerson, BotPersonState

from medialab_web.constants import BOT_PEOPLE_PARTIAL_PATH as PEOPLE

DISCORD_SETTINGS = "/settings?group=discord"
MICK = "100000000000000001"
SAM = "100000000000000002"


def _person(user_id: str, name: str, state: BotPersonState, **fields) -> BotPerson:
    return BotPerson(
        discord_user_id=user_id,
        username=name.lower(),
        display_name=name,
        state=state,
        **{"last_seen_at": datetime(2026, 12, 22, 18, 5, tzinfo=UTC), **fields},
    )


APPROVED = _person(MICK, "Mick", BotPersonState.APPROVED)
WAITING = _person(SAM, "Sam", BotPersonState.WAITING)


def _people(*people: BotPerson) -> AsyncMock:
    return AsyncMock(return_value=BotPeopleResponse(people=list(people)))


async def test_settings_loads_the_section_on_its_own(logged_in, mock_client):
    assert f'hx-get="{PEOPLE}" hx-trigger="load, ' in (await logged_in.get(DISCORD_SETTINGS)).text


async def test_an_approved_person_can_only_be_removed(logged_in, mock_client):
    mock_client.get_bot_people = _people(APPROVED)
    text = (await logged_in.get(PEOPLE)).text
    assert "Mick" in text and "@mick" in text and "2026-12-22 18:05" in text
    assert f'hx-delete="{PEOPLE}/{MICK}"' in text and "hx-confirm" in text
    assert "/approve" not in text and "rude to you too" not in text


async def test_a_waiting_person_can_be_approved_or_forgotten(logged_in, mock_client):
    mock_client.get_bot_people = _people(WAITING)
    text = (await logged_in.get(PEOPLE)).text
    assert f'hx-post="{PEOPLE}/{SAM}/approve"' in text
    assert f'hx-delete="{PEOPLE}/{SAM}"' in text and ">Forget<" in text
    assert "rude to you too" in text


@pytest.mark.parametrize(("on", "method", "label"), [(True, "delete", "on"), (False, "put", "off")])
async def test_messages_are_a_switch_beside_an_approved_person(
    logged_in, mock_client, on, method, label
):
    mock_client.get_bot_people = _people(APPROVED.model_copy(update={"messages_on": on}), WAITING)
    text = (await logged_in.get(PEOPLE)).text
    assert text.count('role="switch"') == 1 and f'aria-checked="{str(on).lower()}"' in text
    assert f'hx-{method}="{PEOPLE}/{MICK}/messages"' in text and f">Messages {label}<" in text


async def test_a_gateway_that_does_not_say_gets_no_switch(logged_in, mock_client):
    mock_client.get_bot_people = _people(APPROVED)
    assert 'role="switch"' not in (await logged_in.get(PEOPLE)).text


async def test_a_name_cannot_carry_markup(logged_in, mock_client):
    mock_client.get_bot_people = _people(
        _person(SAM, "<b>Sam</b>", BotPersonState.WAITING, last_seen_at=None)
    )
    text = (await logged_in.get(PEOPLE)).text
    assert "<b>Sam" not in text and "Has not written" in text


async def test_gateway_down_is_said(logged_in, mock_client):
    mock_client.get_bot_people = AsyncMock(return_value=None)
    text = (await logged_in.get(PEOPLE)).text
    assert "Could not load people" in text and "Look again" in text


@pytest.mark.parametrize(
    ("method", "path", "call"),
    [
        ("POST", f"{PEOPLE}/{SAM}/approve", "approve_bot_person"),
        ("DELETE", f"{PEOPLE}/{SAM}", "remove_bot_person"),
        ("PUT", f"{PEOPLE}/{SAM}/messages", "start_notices_for"),
        ("DELETE", f"{PEOPLE}/{SAM}/messages", "stop_notices_for"),
    ],
)
async def test_an_action_reloads_the_list_or_says_it_failed(
    logged_in, mock_client, method, path, call
):
    mock_client.get_bot_people = _people(APPROVED)
    action = AsyncMock(return_value=APPROVED)
    setattr(mock_client, call, action)
    response = await logged_in.request(method, path)
    assert "@mick" in response.text
    assert response.headers["HX-Trigger"] == "recipients-changed"
    action.assert_awaited_once_with(SAM)
    action.return_value = None
    assert "nothing was changed" in (await logged_in.request(method, path)).text


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", PEOPLE), ("POST", f"{PEOPLE}/{SAM}/approve"), ("DELETE", f"{PEOPLE}/{SAM}")],
)
async def test_a_login_is_needed(client, mock_client, method, path):
    for call in ("get_bot_people", "approve_bot_person", "remove_bot_person"):
        setattr(mock_client, call, AsyncMock())
    await client.request(method, path)
    mock_client.get_bot_people.assert_not_awaited()
    mock_client.approve_bot_person.assert_not_awaited()
    mock_client.remove_bot_person.assert_not_awaited()
