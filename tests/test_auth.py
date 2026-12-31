"""Signing in with a Jellyfin account or the emergency key, and the cookie."""

import logging
from unittest.mock import AsyncMock

import pytest
from itsdangerous import TimestampSigner
from medialab_contracts import EMERGENCY_CALLER, Caller, PersonState, Role, SignInResult

from medialab_web import auth
from medialab_web.auth import ConfigError, check_startup_config, issue_session, read_session
from medialab_web.config import AppConfig
from medialab_web.constants import EMERGENCY_LOGIN_PATH, SESSION_COOKIE_NAME
from medialab_web.schemas.errors import GatewayError
from tests.conftest import PASSWORD, make_person, sign_in_as

SESSION = "a" * 32 + ".key"
FORM = {"name": " Alex ", "password": "their secret"}
SIGNED_OUT = GatewayError(code="SIGNED_OUT", detail="Sign in again.", status_code=401)


async def test_a_jellyfin_account_signs_in(client, mock_client):
    result = SignInResult(state=PersonState.APPROVED, session=SESSION)
    mock_client.sign_in = AsyncMock(return_value=result)
    response = await client.post("/login", data=FORM)
    assert (response.status_code, response.headers["location"]) == (303, "/")
    asked = mock_client.sign_in.await_args.args[0]
    assert (asked.account_name, asked.address) == ("Alex", "127.0.0.1")
    assert asked.password.get_secret_value() == "their secret"
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


async def test_whoever_is_new_waits(client, mock_client):
    result = SignInResult(state=PersonState.WAITING, admins=["Sam", "<b>Kim</b>"])
    mock_client.sign_in = AsyncMock(return_value=result)
    response = await client.post("/login", data=FORM)
    assert SESSION_COOKIE_NAME not in response.cookies
    assert "Ask Sam or &lt;b&gt;Kim" in response.text


@pytest.mark.parametrize(
    ("answer", "status_code", "words"),
    [
        (GatewayError(code="SIGN_IN_REFUSED", detail="x", status_code=401), 401, "Wrong name or"),
        (GatewayError(code="TOO_MANY_TRIES", detail="Wait 15.", status_code=429), 429, "Wait 15."),
        (GatewayError(code="DOWNSTREAM_UNAVAILABLE", detail="x", status_code=502), 503, "cannot"),
        (None, 503, "cannot check that right now"),
    ],
)
async def test_a_refused_sign_in_says_why(client, mock_client, answer, status_code, words):
    mock_client.sign_in = AsyncMock(return_value=answer)
    response = await client.post("/login", data=FORM)
    assert response.status_code == status_code and words in response.text
    assert SESSION_COOKIE_NAME not in response.cookies
    assert "their secret" not in response.text


@pytest.mark.parametrize(
    "form", [{}, {"name": "Alex"}, {"password": "their secret"}, {**FORM, "name": "x" * 201}]
)
async def test_what_was_typed_is_never_repeated(client, mock_client, form, caplog):
    caplog.set_level(logging.DEBUG)
    mock_client.sign_in = AsyncMock(return_value=None)
    response = await client.post("/login", data=form)
    assert response.status_code in (401, 503)
    assert "their secret" not in response.text and "their secret" not in caplog.text


async def test_the_emergency_key_is_an_admin_without_the_gateway(client, mock_client):
    mock_client.who_am_i = AsyncMock()
    response = await client.post(EMERGENCY_LOGIN_PATH, data={"key": PASSWORD})
    assert response.status_code == 303
    client.cookies.set(SESSION_COOKIE_NAME, response.cookies[SESSION_COOKIE_NAME])
    assert (await client.get("/settings?group=people")).status_code == 200
    mock_client.who_am_i.assert_not_awaited()
    mock_client.for_person.assert_called_with(EMERGENCY_CALLER)


@pytest.mark.parametrize("form", [{}, {"key": "nope"}, {"key": "né"}])
async def test_a_wrong_key_is_refused(client, form):
    response = await client.post(EMERGENCY_LOGIN_PATH, data=form)
    assert response.status_code == 401 and "Wrong emergency key" in response.text
    assert SESSION_COOKIE_NAME not in response.cookies


@pytest.mark.parametrize("path", ["/", "/partials/jobs", "/profile", "/library", "/coming-up"])
async def test_nothing_is_shown_without_signing_in(client, path):
    response = await client.get(path)
    assert (response.status_code, response.headers["location"]) == (303, "/login")


def test_a_cookie_names_who_it_was_made_for(test_config):
    for who in (SESSION, EMERGENCY_CALLER):
        assert read_session(test_config, issue_session(test_config, who)) == who


def test_a_changed_old_or_foreign_cookie_is_refused(test_config):
    token = issue_session(test_config, SESSION)
    signer = TimestampSigner(test_config.web_secret_key)
    changed = token.replace("a", "b", 1)
    before_accounts = signer.sign("ok").decode()
    pretends = signer.sign("person:").decode()
    for bad in (None, "", "ok.forged", changed, before_accounts, pretends):
        assert read_session(test_config, bad) is None
    assert read_session(test_config, signer.sign("emergency:").decode()) is None
    expired = test_config.model_copy(update={"session_max_age_seconds": -1})
    assert read_session(expired, token) is None


def test_another_emergency_key_signs_out_who_had_the_old_one(test_config):
    token = issue_session(test_config, EMERGENCY_CALLER)
    assert PASSWORD not in token
    other = test_config.model_copy(update={"web_password": "another"})
    assert read_session(other, token) is None
    assert read_session(other, issue_session(other, SESSION)) == SESSION


@pytest.fixture(autouse=True)
def library(mock_client):
    mock_client.list_library = AsyncMock(return_value=None)


async def test_whoever_the_gateway_signed_out_is_sent_to_login(general, mock_client, monkeypatch):
    assert (await general.get("/library")).status_code == 200
    monkeypatch.setattr(auth, "CALLER_FRESH_SECONDS", 0.0)
    mock_client.who_am_i = AsyncMock(return_value=SIGNED_OUT)
    response = await general.get("/library")
    assert response.headers["location"] == "/login"
    assert f'{SESSION_COOKIE_NAME}=""' in response.headers["set-cookie"]
    fragment = await general.get("/partials/coming-up", headers={"HX-Request": "true"})
    assert fragment.headers["HX-Redirect"] == "/login"


async def test_the_role_is_asked_once_in_a_while(general, mock_client):
    for _ in range(3):
        await general.get("/library")
    mock_client.who_am_i.assert_awaited_once()


async def test_nobody_is_guessed_at_while_the_gateway_is_away(client, mock_client):
    """An admin would be told that something is only for an admin."""
    await sign_in_as(client, mock_client, make_person(role=Role.ADMIN))
    mock_client.who_am_i = AsyncMock(return_value=None)
    for path in ("/settings", "/profile"):
        page = await client.get(path)
        assert page.status_code == 503 and "not answering" in page.text
        assert "signed in with the emergency key" not in page.text and "<nav" not in page.text
    fragment = await client.get("/settings", headers={"HX-Request": "true"})
    assert "<dialog" in fragment.text


@pytest.mark.parametrize("origin", ["http://evil.example", "http://test:8096", "null"])
async def test_a_form_of_another_website_does_nothing(logged_in, mock_client, origin):
    for path in ("/login", "/logout", "/profile/look"):
        response = await logged_in.post(path, headers={"Origin": origin})
        assert response.status_code == 403 and "another website" in response.text
    assert (await logged_in.get("/profile", headers={"Origin": origin})).status_code == 200


async def test_a_form_of_its_own_works(logged_in):
    response = await logged_in.post("/logout", headers={"Origin": "http://test"})
    assert response.status_code == 303


async def test_signing_out_on_every_device(general, mock_client):
    assert "Sign out on every device" in (await general.get("/profile")).text
    mock_client.sign_out_everywhere = AsyncMock(return_value=False)
    failed = await general.post("/logout/everywhere")
    assert failed.status_code == 502 and "still signed in" in failed.text
    mock_client.sign_out_everywhere = AsyncMock(return_value=True)
    response = await general.post("/logout/everywhere")
    assert response.headers["location"] == "/login"
    assert f'{SESSION_COOKIE_NAME}=""' in response.headers["set-cookie"]
    mock_client.sign_out_everywhere.assert_awaited_once_with(make_person().id)


async def test_a_wrong_emergency_key_is_logged_without_it(client, caplog):
    await client.post("/login/emergency", data={"key": "guess-123"})
    assert "wrong emergency key" in caplog.text and "guess-123" not in caplog.text


async def test_a_lost_admin_role_counts_from_the_next_look(client, mock_client, monkeypatch):
    monkeypatch.setattr(auth, "CALLER_FRESH_SECONDS", 0.0)
    await sign_in_as(client, mock_client, make_person(role=Role.ADMIN))
    assert (await client.get("/settings")).status_code == 200
    mock_client.who_am_i = AsyncMock(return_value=None)
    assert (await client.get("/settings")).status_code == 200  # its last word counts
    mock_client.who_am_i = AsyncMock(
        return_value=Caller(person=make_person(), name="Alex", role=Role.GENERAL)
    )
    assert (await client.get("/settings")).status_code == 403


async def test_signing_out(logged_in):
    response = await logged_in.post("/logout")
    assert response.status_code == 303
    assert f'{SESSION_COOKIE_NAME}=""' in response.headers["set-cookie"]


async def test_health_needs_no_login(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "online"


def test_missing_password_refuses_startup():
    with pytest.raises(ConfigError):
        check_startup_config(AppConfig(_env_file=None, web_secret_key="s"))


def test_missing_secret_refuses_startup():
    with pytest.raises(ConfigError):
        check_startup_config(AppConfig(_env_file=None, web_password="p"))


@pytest.mark.parametrize(
    ("path", "form", "field"),
    [("/login", FORM, 'name="name"'), (EMERGENCY_LOGIN_PATH, {"key": "nope"}, 'name="key"')],
)
async def test_login_is_rate_limited(client, mock_client, path, form, field):
    mock_client.sign_in = AsyncMock(return_value=None)
    for _ in range(10):
        await client.post(path, data=form)
    response = await client.post(path, data=form)
    assert response.status_code == 429
    assert "Too many attempts" in response.text and field in response.text
