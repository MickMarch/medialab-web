"""The calls about people, and saying who each call is for."""

import json
import logging

import httpx
import pytest
from medialab_contracts import (
    API_KEY_HEADER,
    PERSON_HEADER,
    AttentionAction,
    AttentionResult,
    Caller,
    CancelResult,
    HouseholdPerson,
    MediaType,
    OptionsSearchRequest,
    PersonState,
    PersonUpdate,
    Role,
    SearchOption,
    SignInRequest,
    SignInResult,
)

from medialab_web.client import OrchestratorClient
from medialab_web.schemas.errors import GatewayError, NotAllowedError
from tests.conftest import ALEX_ID, make_person

BASE = "/api/v1/household"
ALEX = make_person().model_dump(mode="json")


@pytest.fixture
def gateway():
    """A client whose requests are kept in ``seen`` and answered with ``answer``."""
    client = OrchestratorClient(base_url="http://gateway", api_key="k")
    client.seen = []
    client.answer = httpx.Response(200, json={})

    def handle(request: httpx.Request) -> httpx.Response:
        client.seen.append(request)
        return client.answer

    client._transport = httpx.MockTransport(handle)
    return client


async def test_each_client_says_who_it_is_for(gateway):
    gateway.answer = httpx.Response(200, json={"name": "Alex", "role": "general"})
    one, other = gateway.for_person("one"), gateway.for_person("other")
    for client in (one, other, one):
        assert isinstance(await client.who_am_i(), Caller)
    assert [r.headers[PERSON_HEADER] for r in gateway.seen] == ["one", "other", "one"]
    assert all(r.headers[API_KEY_HEADER] == "k" for r in gateway.seen)
    assert one.as_service() is gateway and PERSON_HEADER not in gateway._http.headers


async def test_sign_in_sends_the_password_in_the_body_only(gateway, caplog):
    caplog.set_level(logging.DEBUG)
    gateway.answer = httpx.Response(200, json={"state": "approved", "session": "their session"})
    result = await gateway.for_person("x").sign_in(
        SignInRequest(account_name="alex", password="their secret", address="1.2.3.4")
    )
    assert result == SignInResult(state=PersonState.APPROVED, session="their session")
    sent = gateway.seen[0]
    assert sent.url.path == f"{BASE}/sign-in"
    assert json.loads(sent.content)["password"] == "their secret"
    assert "their secret" not in caplog.text


async def test_an_answer_that_is_not_understood_is_logged_without_its_values(gateway, caplog):
    gateway.answer = httpx.Response(200, json={"state": "nonsense", "session": "their session"})
    result = await gateway.for_person("x").sign_in(
        SignInRequest(account_name="alex", password="pw", address="1.2.3.4")
    )
    assert result is None and "SignInResult" in caplog.text
    assert "their session" not in caplog.text


async def test_the_calls_about_a_person(gateway):
    gateway.answer = httpx.Response(200, json=ALEX)
    client = gateway.for_person("x")
    assert isinstance(await client.approve_person(ALEX_ID, Role.ADMIN), HouseholdPerson)
    change = PersonUpdate(discord_user_id="")
    assert isinstance(await client.update_person(ALEX_ID, change), HouseholdPerson)
    assert isinstance(await client.save_picture(ALEX_ID, b"bytes"), HouseholdPerson)
    assert isinstance(await client.remove_picture(ALEX_ID), HouseholdPerson)
    assert [(r.method, r.url.path, r.content) for r in gateway.seen] == [
        ("POST", f"{BASE}/{ALEX_ID}/approve", b'{"role":"admin"}'),
        ("PUT", f"{BASE}/{ALEX_ID}", b'{"discord_user_id":""}'),
        ("PUT", f"{BASE}/{ALEX_ID}/picture", b"bytes"),
        ("DELETE", f"{BASE}/{ALEX_ID}/picture", b""),
    ]


async def test_answers_without_a_body(gateway):
    gateway.answer = httpx.Response(204)
    client = gateway.for_person("x")
    assert await client.remove_person(ALEX_ID) is True


async def test_a_refusal_keeps_its_words(gateway):
    body = {"status": "error", "code": "NOT_YOURS", "detail": "Sam added this."}
    gateway.answer = httpx.Response(403, json=body)
    client = gateway.for_person("x")
    for result in (
        await client.cancel_title(MediaType.MOVIE, 1),
        await client.remove_person(ALEX_ID),
        await client.update_person(ALEX_ID, PersonUpdate(role=Role.ADMIN)),
    ):
        assert isinstance(result, GatewayError) and result.detail == "Sam added this."
    gateway.answer = httpx.Response(200, json={"is_removed": True, "downloads": 2})
    assert isinstance(await client.cancel_title(MediaType.MOVIE, 1), CancelResult)


async def test_a_picture_or_none(gateway):
    client = gateway.for_person("x")
    gateway.answer = httpx.Response(200, content=b"png", headers={"Content-Type": "image/png"})
    assert await client.person_picture(ALEX_ID) == (b"png", "image/png")
    gateway.answer = httpx.Response(404)
    assert await client.person_picture(ALEX_ID) is None


@pytest.mark.parametrize("code", ["NOT_YOURS", "ADMIN_ONLY", "OTHER"])
async def test_a_plain_change_raises_only_what_is_not_allowed(code):
    body = {"status": "error", "code": code, "detail": "Sam added it."}
    client = OrchestratorClient("http://gateway", "k")
    client._http = httpx.AsyncClient(
        base_url="http://gateway",
        transport=httpx.MockTransport(lambda _: httpx.Response(403, json=body)),
    )
    for call in (
        client.remove_from_watchlist(MediaType.MOVIE, 1),
        client.retry_movie(1),
        client.sign_out_everywhere("a"),
    ):
        if code == "OTHER":
            assert not await call
        else:
            with pytest.raises(NotAllowedError, match="Sam added it"):
                await call


async def test_attention(gateway):
    gateway.answer = httpx.Response(200, json={"items": []})
    client = gateway.for_person("x")
    assert await client.attention() == []
    gateway.answer = httpx.Response(200, json={"text": "Sam is on it."})
    answers = [
        await client.deal_with("job-1", AttentionAction.ASK_ADMIN),
        await client.done_with("a" * 32),
    ]
    assert [answer.text for answer in answers] == ["Sam is on it."] * 2
    assert [(r.method, r.url.path) for r in gateway.seen] == [
        ("GET", "/api/v1/attention"),
        ("POST", "/api/v1/attention/job-1/ask_admin"),
        ("POST", f"/api/v1/library/{'a' * 32}/done-with"),
    ]


async def test_what_goes_on_behind_the_page_is_accepted(gateway):
    client = gateway.for_person("x")
    request = OptionsSearchRequest(item_ids=["job-1"], options=[SearchOption.LOWER_QUALITY])
    title = (MediaType.SHOW, 7)
    gateway.answer = httpx.Response(202, json={"text": "Started for 1."})
    for answer in (
        await client.deal_with_several(*title, ["job-1"], AttentionAction.GIVE_UP),
        await client.search_with_options(*title, request),
        await client.accept_found(*title, "s1"),
    ):
        assert answer == AttentionResult(text="Started for 1.")
    gateway.answer = httpx.Response(200, json={"text": "Nothing was changed."})
    assert (await client.forget_search(*title)).text == "Nothing was changed."
