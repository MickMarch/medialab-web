"""Clean up: what belongs to nothing anymore, and removing the ticked ones."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse
from medialab_contracts import LeftoversRemoveRequest, LeftoversResponse

from medialab_web.auth import require_session
from medialab_web.client import OrchestratorClient
from medialab_web.constants import LEFTOVER_KIND_LABELS, LEFTOVERS_PATH
from medialab_web.deps import get_client
from medialab_web.rendering import failure_dialog, render
from medialab_web.schemas.errors import GatewayError

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_UNREACHABLE = "qBittorrent or the gateway is not reachable, so nothing can be listed."
_NO_ANSWER = "The gateway did not answer. Reload the page to see what is left."
_NOTHING_TICKED = "Tick at least one thing first."


async def _list_context(client: OrchestratorClient) -> dict[str, object]:
    found = await client.leftovers()
    if not isinstance(found, LeftoversResponse):
        return {"error": found.detail if isinstance(found, GatewayError) else _UNREACHABLE}
    groups = [
        (label, [item for item in found.leftovers if item.kind is kind])
        for kind, label in LEFTOVER_KIND_LABELS.items()
    ]
    ticked = [item for item in found.leftovers if item.suggested]
    return {
        "groups": [(label, items) for label, items in groups if items],
        "ticked": len(ticked),
        "ticked_bytes": sum(item.size_bytes for item in ticked),
        "all_ticked": len(ticked) == len(found.leftovers),
    }


@router.get(LEFTOVERS_PATH, response_class=HTMLResponse)
async def leftovers_page(request: Request, client: OrchestratorClient = _CLIENT) -> HTMLResponse:
    return render(request, "leftovers.html", await _list_context(client))


@router.post(LEFTOVERS_PATH, response_class=HTMLResponse)
async def remove(
    request: Request,
    fingerprints: Annotated[str, Form()] = "",
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    """One field with every fingerprint, as in Tidy names."""
    chosen = fingerprints.split()
    if not chosen:
        return failure_dialog(request, _NOTHING_TICKED, status.HTTP_422_UNPROCESSABLE_CONTENT)
    result = await client.remove_leftovers(LeftoversRemoveRequest(fingerprints=chosen))
    if result is None:
        return failure_dialog(request, _NO_ANSWER)
    if isinstance(result, GatewayError):
        return failure_dialog(request, result.detail)
    context = {**await _list_context(client), "result": result}
    return render(request, "partials/leftovers.html", context)
