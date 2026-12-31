"""The People section of Settings: who may use medialab, on the page and on Discord."""

from asyncio import gather
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Path, Request, status
from fastapi.responses import HTMLResponse
from medialab_contracts import (
    ACCOUNT_ID_PATTERN,
    HouseholdPerson,
    PersonUpdate,
    Role,
)

from medialab_web.auth import require_admin
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    BOT_PERSON_APPROVE_PATH,
    BOT_PERSON_MESSAGES_PATH,
    BOT_PERSON_PATH,
    HOUSEHOLD_APPROVE_PATH,
    HOUSEHOLD_PARTIAL_PATH,
    HOUSEHOLD_PERSON_PATH,
)
from medialab_web.deps import get_client
from medialab_web.rendering import failure_dialog, render
from medialab_web.schemas.errors import GatewayError

router = APIRouter(dependencies=[Depends(require_admin)])

_CLIENT = Depends(get_client)
_NOT_DONE = "The gateway did not accept that; nothing was changed. Reload the page and try again."

PersonId = Annotated[str, Path(pattern=ACCOUNT_ID_PATTERN)]


async def _people(request: Request, client: OrchestratorClient) -> HTMLResponse:
    household, bot = await gather(client.household(), client.get_bot_people())
    connected = {p.discord_user_id for p in household.people} if household else set()
    on_discord = bot.people if bot else []
    context = {
        "household": household,
        "bot": bot,
        "by_discord_id": {p.discord_user_id: p for p in on_discord},
        "discord_only": [p for p in on_discord if p.discord_user_id not in connected],
    }
    return render(request, "partials/people.html", context)


async def _changed(
    request: Request,
    client: OrchestratorClient,
    done: HouseholdPerson | GatewayError | bool | None,
) -> HTMLResponse:
    """The list after an action, or why it was refused."""
    if isinstance(done, GatewayError):
        return failure_dialog(request, done.detail, status.HTTP_409_CONFLICT)
    if not done:
        return failure_dialog(request, _NOT_DONE)
    return await _people(request, client)


@router.get(HOUSEHOLD_PARTIAL_PATH, response_class=HTMLResponse)
async def people(request: Request, client: OrchestratorClient = _CLIENT) -> HTMLResponse:
    return await _people(request, client)


@router.post(HOUSEHOLD_APPROVE_PATH, response_class=HTMLResponse)
async def approve(
    request: Request,
    person_id: PersonId,
    role: Annotated[Role, Form()] = Role.GENERAL,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    return await _changed(request, client, await client.approve_person(person_id, role))


@router.put(HOUSEHOLD_PERSON_PATH, response_class=HTMLResponse)
async def change(
    request: Request,
    person_id: PersonId,
    role: Annotated[Role | None, Form()] = None,
    discord: Annotated[int | None, Form()] = None,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    """Their role, or which Discord person they are; 0 is nobody."""
    wanted = PersonUpdate(role=role)
    if discord is not None:
        wanted.discord_user_id = str(discord) if discord else ""
    return await _changed(request, client, await client.update_person(person_id, wanted))


@router.delete(HOUSEHOLD_PERSON_PATH, response_class=HTMLResponse)
async def remove(
    request: Request, person_id: PersonId, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    return await _changed(request, client, await client.remove_person(person_id))


# --- on Discord ---


@router.post(BOT_PERSON_APPROVE_PATH, response_class=HTMLResponse)
async def approve_on_discord(
    request: Request, discord_user_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    approved = await client.approve_bot_person(str(discord_user_id))
    return await _changed(request, client, approved is not None)


@router.put(BOT_PERSON_MESSAGES_PATH, response_class=HTMLResponse)
async def messages_on(
    request: Request, discord_user_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    return await _changed(request, client, await client.start_notices_for(str(discord_user_id)))


@router.delete(BOT_PERSON_MESSAGES_PATH, response_class=HTMLResponse)
async def messages_off(
    request: Request, discord_user_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    return await _changed(request, client, await client.stop_notices_for(str(discord_user_id)))


@router.delete(BOT_PERSON_PATH, response_class=HTMLResponse)
async def remove_from_discord(
    request: Request, discord_user_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    return await _changed(request, client, await client.remove_bot_person(str(discord_user_id)))
