"""Profile: the name, picture, messages and look of whoever is signed in."""

from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    PICTURE_MAX_BYTES,
    BotPeopleResponse,
    BotPerson,
    BotPersonState,
    PersonUpdate,
)

from medialab_web.schemas.errors import GatewayError
from tests.conftest import ALEX_ID, make_person, sign_in_as

DISCORD_ID = "100000000000000001"
PICTURE = f"/household/{ALEX_ID}/picture"
BAD_PICTURE = GatewayError(code="INVALID_INPUT", detail="That is not a picture.", status_code=422)


async def test_shows_the_name_and_a_letter(general):
    text = (await general.get("/profile")).text
    assert 'value="Alex"' in text and ">A</span>" in text and "Add a picture" in text
    assert "Discord messages" not in text


async def test_the_picture_changes_address_when_it_changes(client, mock_client):
    await sign_in_as(client, mock_client, make_person(picture_tag="t 1"))
    text = (await client.get("/profile")).text
    assert f'src="{PICTURE}?v=t+1"' in text and "Remove picture" in text


async def test_the_emergency_key_has_no_name_or_picture(logged_in, mock_client):
    text = (await logged_in.get("/profile")).text
    assert "emergency key" in text and 'name="theme"' in text and 'name="name"' not in text
    mock_client.save_picture = AsyncMock()
    assert (await logged_in.put("/profile/picture", content=b"x")).status_code == 403
    assert (await logged_in.post("/profile/name", data={"name": "x"})).status_code == 403
    mock_client.save_picture.assert_not_awaited()


async def test_a_new_name_shows_at_once(general, mock_client):
    mock_client.update_person = AsyncMock(return_value=make_person(name="Al"))
    response = await general.post("/profile/name", data={"name": "Al"})
    assert response.headers["location"] == "/profile"
    mock_client.update_person.assert_awaited_once_with(ALEX_ID, PersonUpdate(name="Al"))
    await general.get("/profile")
    assert mock_client.who_am_i.await_count == 2


@pytest.mark.parametrize("name", ["", "   ", "x" * 41])
async def test_a_name_that_cannot_be_is_said(general, mock_client, name):
    mock_client.update_person = AsyncMock()
    response = await general.post("/profile/name", data={"name": name})
    assert response.status_code == 422 and "1 to 40 characters" in response.text
    mock_client.update_person.assert_not_awaited()


async def test_a_picture_is_saved_and_removed(general, mock_client):
    mock_client.save_picture = AsyncMock(return_value=make_person(picture_tag="1"))
    mock_client.remove_picture = AsyncMock(return_value=make_person())
    assert (await general.put("/profile/picture", content=b"bytes")).status_code == 204
    mock_client.save_picture.assert_awaited_once_with(ALEX_ID, b"bytes")
    assert (await general.delete("/profile/picture")).status_code == 204
    mock_client.remove_picture.assert_awaited_once_with(ALEX_ID)


async def test_a_file_that_is_not_a_picture_is_said(general, mock_client):
    mock_client.save_picture = AsyncMock(return_value=BAD_PICTURE)
    response = await general.put("/profile/picture", content=b"no")
    assert (response.status_code, response.text) == (422, "That is not a picture.")
    assert response.headers["content-type"].startswith("text/plain")


async def test_a_file_that_is_too_large_never_reaches_the_gateway(general, mock_client):
    mock_client.save_picture = AsyncMock()
    response = await general.put("/profile/picture", content=b"x" * (PICTURE_MAX_BYTES + 1))
    assert response.status_code == 413 and "10 MB" in response.text
    mock_client.save_picture.assert_not_awaited()


async def test_only_a_picture_is_served_as_one(general, mock_client):
    mock_client.person_picture = AsyncMock(return_value=(b"png", "image/png"))
    response = await general.get(PICTURE)
    assert response.content == b"png" and response.headers["content-type"] == "image/png"
    for bad in (None, (b"<script>", "text/html")):
        mock_client.person_picture = AsyncMock(return_value=bad)
        assert (await general.get(PICTURE)).status_code == 404
    assert (await general.get("/household/nobody/picture")).status_code == 422


async def test_messages_are_switched_for_oneself(client, mock_client):
    await sign_in_as(client, mock_client, make_person(discord_user_id=DISCORD_ID))
    on_discord = BotPerson(
        discord_user_id=DISCORD_ID,
        username="alex",
        display_name="Alex",
        state=BotPersonState.APPROVED,
        messages_on=False,
    )
    mock_client.get_bot_people = AsyncMock(return_value=BotPeopleResponse(people=[on_discord]))
    assert ">Messages off<" in (await client.get("/profile")).text
    mock_client.as_service.assert_called()
    mock_client.start_notices_for = AsyncMock(return_value=on_discord)
    assert ">Messages on<" in (await client.put("/partials/profile/messages")).text
    mock_client.start_notices_for.assert_awaited_once_with(DISCORD_ID)
    mock_client.stop_notices_for = AsyncMock(return_value=None)
    assert "nothing was changed" in (await client.delete("/partials/profile/messages")).text
