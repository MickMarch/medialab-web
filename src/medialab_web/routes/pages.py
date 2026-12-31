"""Full pages: signing in and out, and the shell of All downloads."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from medialab_contracts import (
    EMERGENCY_CALLER,
    AccessCode,
    PersonState,
    SignInRequest,
    SignInResult,
)
from pydantic import SecretStr, ValidationError
from slowapi.util import get_remote_address

from medialab_web.auth import (
    Visitor,
    is_emergency_key,
    issue_session,
    read_session,
    require_admin,
    require_session,
)
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    ALL_DOWNLOADS_PATH,
    DEFAULT_START_PAGE,
    EMERGENCY_LOGIN_PATH,
    HOME_PATH,
    LOGIN_PATH,
    LOGOUT_PATH,
    NOT_ALLOWED_TITLE,
    SESSION_COOKIE_NAME,
    SIGN_OUT_EVERYWHERE_PATH,
    START_PAGE_COOKIE,
    START_PAGE_PATHS,
)
from medialab_web.deps import get_client, get_service_client
from medialab_web.limiter import LOGIN_RATE_LIMIT, limiter
from medialab_web.rendering import remembered, render
from medialab_web.routes.search import search_timeout_seconds
from medialab_web.schemas.errors import GatewayError

router = APIRouter()
logger = logging.getLogger(__name__)

_CLIENT = Depends(get_client)
_SERVICE_CLIENT = Depends(get_service_client)
_LOGIN_PAGE = "login.html"
_NOT_SIGNED_OUT = "medialab did not answer, so every device is still signed in. Try again."
_WRONG = "Wrong name or password."
_WRONG_KEY = "Wrong emergency key."
_CANNOT_CHECK = "medialab cannot check that right now. Try again in a moment."
# Not required here: the answer about a missing field would repeat what was typed.
_Typed = Annotated[str, Form()]


@router.get(LOGIN_PATH, response_class=HTMLResponse)
async def login_form(request: Request) -> HTMLResponse:
    return render(request, _LOGIN_PAGE, {})


@router.get(EMERGENCY_LOGIN_PATH, response_class=HTMLResponse)
async def emergency_form(request: Request) -> HTMLResponse:
    return render(request, _LOGIN_PAGE, {"is_emergency": True})


def _signed_in(request: Request, who: str) -> RedirectResponse:
    cfg = request.app.state.config
    response = RedirectResponse(HOME_PATH, status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        SESSION_COOKIE_NAME,
        issue_session(cfg, who),
        max_age=cfg.session_max_age_seconds,
        httponly=True,
        samesite="lax",
    )
    return response


def _refused(request: Request, result: SignInResult | GatewayError | None) -> HTMLResponse:
    error, status_code = _CANNOT_CHECK, status.HTTP_503_SERVICE_UNAVAILABLE
    if isinstance(result, GatewayError):
        if result.code == AccessCode.SIGN_IN_REFUSED.value:
            error, status_code = _WRONG, status.HTTP_401_UNAUTHORIZED
        elif result.code == AccessCode.TOO_MANY_TRIES.value:
            error, status_code = result.detail, status.HTTP_429_TOO_MANY_REQUESTS
    return render(request, _LOGIN_PAGE, {"error": error}, status_code=status_code)


@router.post(LOGIN_PATH, response_model=None)
@limiter.limit(LOGIN_RATE_LIMIT)
async def login(
    request: Request,
    name: _Typed = "",
    password: _Typed = "",
    client: OrchestratorClient = _SERVICE_CLIENT,
) -> HTMLResponse | RedirectResponse:
    """With a Jellyfin name and password. Whoever is new waits for an admin."""
    try:
        asked = SignInRequest(
            account_name=name.strip(),
            password=SecretStr(password),
            address=get_remote_address(request),
        )
    except ValidationError:
        return render(
            request, _LOGIN_PAGE, {"error": _WRONG}, status_code=status.HTTP_401_UNAUTHORIZED
        )
    result = await client.sign_in(asked)
    if isinstance(result, SignInResult):
        if result.state is PersonState.WAITING:
            return render(request, _LOGIN_PAGE, {"is_waiting": True, "admins": result.admins})
        if result.session:
            return _signed_in(request, result.session)
    return _refused(request, result)


@router.post(EMERGENCY_LOGIN_PATH, response_model=None)
@limiter.limit(LOGIN_RATE_LIMIT)
async def emergency_login(request: Request, key: _Typed = "") -> HTMLResponse | RedirectResponse:
    if is_emergency_key(request.app.state.config, key):
        return _signed_in(request, EMERGENCY_CALLER)
    logger.warning("A wrong emergency key was tried from %s", get_remote_address(request))
    return render(
        request,
        _LOGIN_PAGE,
        {"error": _WRONG_KEY, "is_emergency": True},
        status_code=status.HTTP_401_UNAUTHORIZED,
    )


@router.post(SIGN_OUT_EVERYWHERE_PATH, response_model=None)
async def sign_out_everywhere(
    request: Request,
    visitor: Annotated[Visitor, Depends(require_session)],
    client: Annotated[OrchestratorClient, Depends(get_client)],
) -> HTMLResponse | RedirectResponse:
    person = visitor.caller.person
    if person is not None and not await client.sign_out_everywhere(person.id):
        context = {"title": NOT_ALLOWED_TITLE, "message": _NOT_SIGNED_OUT}
        return render(request, "refused.html", context, status.HTTP_502_BAD_GATEWAY)
    return await logout(request)


@router.post(LOGOUT_PATH)
async def logout(request: Request) -> RedirectResponse:
    session = read_session(request.app.state.config, request.cookies.get(SESSION_COOKIE_NAME))
    if session is not None:
        request.app.state.callers.forget(session)
    response = RedirectResponse(LOGIN_PATH, status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(SESSION_COOKIE_NAME)
    return response


@router.get(HOME_PATH, dependencies=[Depends(require_session)])
async def home(request: Request) -> RedirectResponse:
    start = remembered(request, START_PAGE_COOKIE, DEFAULT_START_PAGE)
    return RedirectResponse(START_PAGE_PATHS[start], status_code=status.HTTP_303_SEE_OTHER)


@router.get(ALL_DOWNLOADS_PATH, response_class=HTMLResponse, dependencies=[Depends(require_admin)])
async def all_downloads_page(
    request: Request, status_filter: str | None = None, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    # The shell only; the table and storage panel load themselves via HTMX so
    # a slow gateway never blocks the page. The search timeout sizes the
    # searching bar that Redo shows.
    return render(
        request,
        "all_downloads.html",
        {
            "status_filter": status_filter or "",
            "search_timeout": await search_timeout_seconds(client),
        },
    )
