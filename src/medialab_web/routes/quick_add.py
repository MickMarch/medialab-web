"""Adding with one tap, and taking it back. Nothing opens: each answer takes the
place of the button."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse
from medialab_contracts import CancelResult

from medialab_web.auth import require_session
from medialab_web.client import OrchestratorClient
from medialab_web.constants import QUICK_ADD_PATH
from medialab_web.deps import get_client
from medialab_web.rendering import render
from medialab_web.schemas.quick_add import QuickAdd

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_FRAGMENT = "partials/quick_add_state.html"


@router.post(QUICK_ADD_PATH, response_class=HTMLResponse)
async def quick_add(
    request: Request, asked: Annotated[QuickAdd, Form()], client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    result = await client.add_to_library(
        asked.media_type, asked.tmdb_id, asked.season, asked.episode
    )
    state = "failed"
    if result is not None:
        state = "added" if result.can_undo else "there"
    context = {"asked": asked, "state": state}
    code = status.HTTP_200_OK if result is not None else status.HTTP_502_BAD_GATEWAY
    return render(request, _FRAGMENT, context, status_code=code)


@router.delete(QUICK_ADD_PATH, response_class=HTMLResponse)
async def undo(
    request: Request, asked: Annotated[QuickAdd, Query()], client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    result = await client.undo_add(asked.media_type, asked.tmdb_id, asked.season, asked.episode)
    is_undone = isinstance(result, CancelResult) and bool(result.is_removed or result.downloads)
    context = {"asked": asked, "state": "undone" if is_undone else "kept"}
    is_answered = isinstance(result, CancelResult)
    code = status.HTTP_200_OK if is_answered else status.HTTP_502_BAD_GATEWAY
    return render(request, _FRAGMENT, context, status_code=code)
