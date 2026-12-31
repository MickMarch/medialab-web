"""People in Settings: who signed in, and who is on Discord only."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    BotPeopleResponse,
    BotPerson,
    BotPersonState,
    HouseholdResponse,
    PersonState,
    PersonUpdate,
    Role,
)

from medialab_web.constants import BOT_PEOPLE_PARTIAL_PATH as DISCORD
from medialab_web.constants import HOUSEHOLD_PARTIAL_PATH as PEOPLE
from medialab_web.schemas.errors import GatewayError
from tests.conftest import ALEX_ID, make_person

MICK = "100000000000000001"
SAM = "100000000000000002"


def _discord(user_id: str, name: str, state: BotPersonState, **fields) -> BotPerson:
    return BotPerson(
        discord_user_id=user_id,
        username=name.lower(),
        display_name=name,
        state=state,
        **{"last_seen_at": datetime(2026, 12, 22, 18, 5, tzinfo=UTC), **fields},
    )


APPROVED = _discord(MICK, "Mick", BotPersonState.APPROVED, messages_on=True)
WAITING = _discord(SAM, "Sam", BotPersonState.WAITING)


@pytest.fixture
def people(mock_client):
    def fill(*household, bot=()):
        mock_client.household = AsyncMock(return_value=HouseholdResponse(people=list(household)))
        mock_client.get_bot_people = AsyncMock(return_value=BotPeopleResponse(people=list(bot)))

    fill()
    return fill


async def test_whoever_waits_can_be_approved_or_refused(logged_in, people):
    people(make_person(state=PersonState.WAITING))
    text = (await logged_in.get(PEOPLE)).text
    assert ">Alex<" in text and ">Waiting<" in text and ">Refuse<" in text
    assert text.count(f'hx-post="{PEOPLE}/{ALEX_ID}/approve"') == 2
    assert "Not connected" not in text


async def test_somebody_approved_shows_their_role_and_discord(logged_in, people):
    people(make_person(discord_user_id=MICK), bot=[APPROVED, WAITING])
    text = (await logged_in.get(PEOPLE)).text
    assert ">General<" in text and ">Make admin<" in text
    assert f'<option value="{MICK}" selected>Mick</option>' in text
    assert text.count("@mick") == 0 and "@sam" in text
    assert f'hx-delete="{DISCORD}/{MICK}/messages"' in text


async def test_only_approved_discord_people_can_be_connected(logged_in, people):
    people(make_person(), bot=[APPROVED, WAITING])
    text = (await logged_in.get(PEOPLE)).text
    assert f'<option value="{MICK}">' in text and f'<option value="{SAM}">' not in text


async def test_an_account_jellyfin_refuses_is_said(logged_in, people):
    people(make_person(is_enabled=False))
    assert "no longer lets this account in" in (await logged_in.get(PEOPLE)).text


async def test_a_name_cannot_carry_markup(logged_in, people):
    people(
        make_person(name="<b>Al</b>"),
        bot=[_discord(SAM, "<b>Sam</b>", BotPersonState.WAITING, last_seen_at=None)],
    )
    text = (await logged_in.get(PEOPLE)).text
    assert "<b>Al" not in text and "<b>Sam" not in text and "Has not written" in text


async def test_gateway_down_is_said(logged_in, mock_client):
    mock_client.household = AsyncMock(return_value=None)
    text = (await logged_in.get(PEOPLE)).text
    assert "Could not load people" in text and "people on Discord" in text and "Look again" in text


async def test_each_change_reaches_the_gateway(logged_in, mock_client, people):
    alex = make_person()
    path = f"{PEOPLE}/{ALEX_ID}"
    mock_client.approve_person = AsyncMock(return_value=alex)
    mock_client.update_person = AsyncMock(return_value=alex)
    mock_client.remove_person = AsyncMock(return_value=True)
    await logged_in.post(f"{path}/approve", data={"role": "admin"})
    mock_client.approve_person.assert_awaited_once_with(ALEX_ID, Role.ADMIN)
    for form, change in (
        ({"role": "general"}, PersonUpdate(role=Role.GENERAL)),
        ({"discord": MICK}, PersonUpdate(discord_user_id=MICK)),
        ({"discord": "0"}, PersonUpdate(discord_user_id="")),
    ):
        response = await logged_in.put(path, data=form)
        assert response.status_code == 200 and "Look again" in response.text
        mock_client.update_person.assert_awaited_with(ALEX_ID, change)
    assert (await logged_in.delete(path)).status_code == 200
    mock_client.remove_person.assert_awaited_once_with(ALEX_ID)


async def test_a_refusal_is_told_in_the_gateways_words(logged_in, mock_client, people):
    refusal = GatewayError(code="INVALID_INPUT", detail="This is the only admin.", status_code=409)
    mock_client.remove_person = AsyncMock(return_value=refusal)
    assert "This is the only admin." in (await logged_in.delete(f"{PEOPLE}/{ALEX_ID}")).text
    mock_client.remove_person = AsyncMock(return_value=False)
    assert "nothing was changed" in (await logged_in.delete(f"{PEOPLE}/{ALEX_ID}")).text


async def test_an_address_that_is_no_person_is_refused(logged_in, mock_client):
    mock_client.remove_person = AsyncMock()
    assert (await logged_in.delete(f"{PEOPLE}/..%2Fsettings")).status_code in (404, 422)
    assert (await logged_in.delete(f"{PEOPLE}/nobody")).status_code == 422
    mock_client.remove_person.assert_not_awaited()


@pytest.mark.parametrize(
    ("method", "path", "call"),
    [
        ("POST", f"{DISCORD}/{SAM}/approve", "approve_bot_person"),
        ("DELETE", f"{DISCORD}/{SAM}", "remove_bot_person"),
        ("PUT", f"{DISCORD}/{SAM}/messages", "start_notices_for"),
        ("DELETE", f"{DISCORD}/{SAM}/messages", "stop_notices_for"),
    ],
)
async def test_a_discord_action_reloads_the_list_or_says_it_failed(
    logged_in, mock_client, people, method, path, call
):
    people(bot=[APPROVED])
    action = AsyncMock(return_value=APPROVED)
    setattr(mock_client, call, action)
    assert "@mick" in (await logged_in.request(method, path)).text
    action.assert_awaited_once_with(SAM)
    action.return_value = None
    assert "nothing was changed" in (await logged_in.request(method, path)).text
