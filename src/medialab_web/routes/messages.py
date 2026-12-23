"""The Messages section of Settings: every Discord message and what became of it."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from medialab_web.auth import require_session
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    HX_TRIGGER_HEADER,
    MESSAGE_RECIPIENT_PATH,
    MESSAGE_RETRY_PATH,
    MESSAGES_PARTIAL_PATH,
    MESSAGES_TEST_PATH,
    PEOPLE_CHANGED_EVENT,
)
from medialab_web.deps import get_client
from medialab_web.rendering import failure_dialog, render

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_NOT_DONE = "The gateway did not accept that; nothing was changed. Reload the page and try again."


async def _messages(request: Request, client: OrchestratorClient) -> HTMLResponse:
    return render(request, "partials/messages.html", {"messages": await client.get_notices()})


@router.get(MESSAGES_PARTIAL_PATH, response_class=HTMLResponse)
async def messages(request: Request, client: OrchestratorClient = _CLIENT) -> HTMLResponse:
    return await _messages(request, client)


@router.post(MESSAGES_TEST_PATH, response_class=HTMLResponse)
async def send_test(request: Request, client: OrchestratorClient = _CLIENT) -> HTMLResponse:
    if not await client.send_test_notice():
        return failure_dialog(request, _NOT_DONE)
    return await _messages(request, client)


@router.post(MESSAGE_RETRY_PATH, response_class=HTMLResponse)
async def send_again(
    request: Request, notice_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    if not await client.retry_notice(notice_id):
        return failure_dialog(request, _NOT_DONE)
    return await _messages(request, client)


@router.delete(MESSAGE_RECIPIENT_PATH, response_class=HTMLResponse)
async def stop_for(
    request: Request, recipient_id: int, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    if not await client.stop_notices_for(str(recipient_id)):
        return failure_dialog(request, _NOT_DONE)
    response = await _messages(request, client)
    response.headers[HX_TRIGGER_HEADER] = PEOPLE_CHANGED_EVENT
    return response
