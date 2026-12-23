"""The Discord people section of Settings: who may use the bot."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from medialab_web.auth import require_session
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    BOT_PEOPLE_PARTIAL_PATH,
    BOT_PERSON_APPROVE_PATH,
    BOT_PERSON_MESSAGES_PATH,
    BOT_PERSON_PATH,
    HX_TRIGGER_HEADER,
    RECIPIENTS_CHANGED_EVENT,
)
from medialab_web.deps import get_client
from medialab_web.rendering import failure_dialog, render

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_NOT_DONE = "The gateway did not accept that; nothing was changed. Reload the page and try again."


async def _people(request: Request, client: OrchestratorClient) -> HTMLResponse:
    return render(request, "partials/bot_people.html", {"people": await client.get_bot_people()})


async def _changed(request: Request, client: OrchestratorClient, done: bool) -> HTMLResponse:
    """The list after an action, which also changed who gets messages."""
    if not done:
        return failure_dialog(request, _NOT_DONE)
    response = await _people(request, client)
    response.headers[HX_TRIGGER_HEADER] = RECIPIENTS_CHANGED_EVENT
    return response


@router.get(BOT_PEOPLE_PARTIAL_PATH, response_class=HTMLResponse)
async def people(request: Request, client: OrchestratorClient = _CLIENT) -> HTMLResponse:
    return await _people(request, client)


@router.post(BOT_PERSON_APPROVE_PATH, response_class=HTMLResponse)
async def approve(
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
async def remove(
    request: Request, discord_user_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    return await _changed(request, client, await client.remove_bot_person(str(discord_user_id)))
