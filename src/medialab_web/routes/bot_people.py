"""The Discord people section of Settings: who may use the bot."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from medialab_web.auth import require_session
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    BOT_PEOPLE_PARTIAL_PATH,
    BOT_PERSON_APPROVE_PATH,
    BOT_PERSON_PATH,
)
from medialab_web.deps import get_client
from medialab_web.rendering import failure_dialog, render

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_NOT_DONE = "The gateway did not accept that; nothing was changed. Reload the page and try again."


async def _people(request: Request, client: OrchestratorClient) -> HTMLResponse:
    return render(request, "partials/bot_people.html", {"people": await client.get_bot_people()})


@router.get(BOT_PEOPLE_PARTIAL_PATH, response_class=HTMLResponse)
async def people(request: Request, client: OrchestratorClient = _CLIENT) -> HTMLResponse:
    return await _people(request, client)


@router.post(BOT_PERSON_APPROVE_PATH, response_class=HTMLResponse)
async def approve(
    request: Request, discord_user_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    if await client.approve_bot_person(str(discord_user_id)) is None:
        return failure_dialog(request, _NOT_DONE)
    return await _people(request, client)


@router.delete(BOT_PERSON_PATH, response_class=HTMLResponse)
async def remove(
    request: Request, discord_user_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    if not await client.remove_bot_person(str(discord_user_id)):
        return failure_dialog(request, _NOT_DONE)
    return await _people(request, client)
