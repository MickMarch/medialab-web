"""Profile: the name, picture and look of whoever is signed in, and everyone's picture."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Path, Request, status
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from medialab_contracts import (
    ACCOUNT_ID_PATTERN,
    PERSON_NAME_MAX_LENGTH,
    PICTURE_MAX_BYTES,
    HouseholdPerson,
    PersonUpdate,
)
from pydantic import ValidationError

from medialab_web.auth import Visitor, require_session
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    APPEARANCE_COOKIE_SECONDS,
    APPEARANCE_PATH,
    LIBRARY_POSTER_HEADERS,
    PERSON_PICTURE_PATH,
    POSTER_TYPES,
    PROFILE_MESSAGES_PATH,
    PROFILE_NAME_PATH,
    PROFILE_PATH,
    PROFILE_PICTURE_PATH,
    START_PAGE_COOKIE,
    THEME_COOKIE,
    THEME_MODE_COOKIE,
    StartPage,
    Theme,
    ThemeMode,
)
from medialab_web.deps import get_client
from medialab_web.rendering import failure_dialog, render
from medialab_web.schemas.errors import GatewayError

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_VISITOR = Depends(require_session)
_THEME_FORM = Form(...)
_MODE_FORM = Form(...)
_START_FORM = Form(None)
_NO_ANSWER = "medialab did not answer, so nothing was changed. Try again in a moment."
_NAME_RULE = f"Type a name of 1 to {PERSON_NAME_MAX_LENGTH} characters."
_TOO_LARGE = f"That picture is larger than {PICTURE_MAX_BYTES // 1024 // 1024} MB."

PersonId = Annotated[str, Path(pattern=ACCOUNT_ID_PATTERN)]


def _person(visitor: Visitor) -> HouseholdPerson:
    """Whoever used the emergency key has no name, picture or messages."""
    if visitor.caller.person is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN)
    return visitor.caller.person


async def _messages_on(client: OrchestratorClient, person: HouseholdPerson) -> bool | None:
    """``None`` for somebody who is not connected to Discord, or when it is not known."""
    if person.discord_user_id is None:
        return None
    found = await client.as_service().get_bot_people()
    known = found.people if found else []
    return next((p.messages_on for p in known if p.discord_user_id == person.discord_user_id), None)


@router.get(PROFILE_PATH, response_class=HTMLResponse)
async def profile_page(
    request: Request, visitor: Visitor = _VISITOR, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    person = visitor.caller.person
    messages_on = await _messages_on(client, person) if person else None
    return render(request, "profile.html", {"person": person, "messages_on": messages_on})


@router.post(PROFILE_NAME_PATH, response_model=None)
async def save_name(
    request: Request,
    name: Annotated[str, Form()] = "",
    visitor: Visitor = _VISITOR,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse | RedirectResponse:
    person = _person(visitor)
    try:
        change = PersonUpdate(name=name)
    except ValidationError:
        error = _NAME_RULE
    else:
        result = await client.update_person(person.id, change)
        if isinstance(result, HouseholdPerson):
            request.app.state.callers.forget(visitor.session)
            return RedirectResponse(PROFILE_PATH, status_code=status.HTTP_303_SEE_OTHER)
        error = result.detail if isinstance(result, GatewayError) else _NO_ANSWER
    context = {
        "person": person,
        "messages_on": await _messages_on(client, person),
        "name_error": error,
    }
    return render(
        request, "profile.html", context, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT
    )


def _picture_answer(
    request: Request, visitor: Visitor, result: HouseholdPerson | GatewayError | None
) -> Response:
    if isinstance(result, HouseholdPerson):
        request.app.state.callers.forget(visitor.session)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    if isinstance(result, GatewayError):
        return PlainTextResponse(result.detail, result.status_code)
    return PlainTextResponse(_NO_ANSWER, status.HTTP_502_BAD_GATEWAY)


@router.put(PROFILE_PICTURE_PATH)
async def save_picture(
    request: Request, visitor: Visitor = _VISITOR, client: OrchestratorClient = _CLIENT
) -> Response:
    """The body is the file itself. An answer with text says what was wrong."""
    person = _person(visitor)
    picture = bytearray()
    async for chunk in request.stream():
        picture += chunk
        if len(picture) > PICTURE_MAX_BYTES:
            return PlainTextResponse(_TOO_LARGE, status.HTTP_413_CONTENT_TOO_LARGE)
    return _picture_answer(request, visitor, await client.save_picture(person.id, bytes(picture)))


@router.delete(PROFILE_PICTURE_PATH)
async def remove_picture(
    request: Request, visitor: Visitor = _VISITOR, client: OrchestratorClient = _CLIENT
) -> Response:
    return _picture_answer(request, visitor, await client.remove_picture(_person(visitor).id))


@router.post(APPEARANCE_PATH)
async def save_look(
    theme: Theme = _THEME_FORM,
    mode: ThemeMode = _MODE_FORM,
    start: StartPage | None = _START_FORM,
) -> RedirectResponse:
    """Kept in this browser's cookies, so each person has their own look."""
    response = RedirectResponse(PROFILE_PATH, status_code=status.HTTP_303_SEE_OTHER)
    choices = {THEME_COOKIE: theme.value, THEME_MODE_COOKIE: mode.value}
    if start is not None:  # the page leaves it out unless it was changed
        choices[START_PAGE_COOKIE] = start.value
    for name, value in choices.items():
        response.set_cookie(
            name, value, max_age=APPEARANCE_COOKIE_SECONDS, httponly=True, samesite="lax"
        )
    return response


@router.put(PROFILE_MESSAGES_PATH, response_class=HTMLResponse)
@router.delete(PROFILE_MESSAGES_PATH, response_class=HTMLResponse)
async def switch_messages(
    request: Request, visitor: Visitor = _VISITOR, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    """Discord messages about what is ready, for whoever is signed in."""
    discord_user_id = _person(visitor).discord_user_id
    is_on = request.method == "PUT"
    switch = client.start_notices_for if is_on else client.stop_notices_for
    if discord_user_id is None or not await switch(discord_user_id):
        return failure_dialog(request, _NO_ANSWER)
    return render(request, "partials/profile_messages.html", {"messages_on": is_on})


@router.get(PERSON_PICTURE_PATH)
async def picture(person_id: PersonId, client: OrchestratorClient = _CLIENT) -> Response:
    image = await client.person_picture(person_id)
    if image is None or image[1] not in POSTER_TYPES:
        return Response(status_code=status.HTTP_404_NOT_FOUND)
    return Response(image[0], media_type=image[1], headers=LIBRARY_POSTER_HEADERS)
