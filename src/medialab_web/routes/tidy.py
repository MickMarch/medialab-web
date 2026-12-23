"""Tidy names: what giving the library Jellyfin's documented names would change,
renaming the ticked titles, and continuing or undoing the last run."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse, Response
from medialab_contracts import (
    LIBRARY_ITEM_ID_PATTERN,
    TidyPreview,
    TidyRun,
    TidyRunRequest,
    TidyState,
)

from medialab_web.auth import require_session
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    TIDY_CONTINUE_PATH,
    TIDY_DONE_STATES,
    TIDY_PARTIAL_PATH,
    TIDY_PATH,
    TIDY_UNDO_PATH,
    TIDY_UNFINISHED_STATES,
)
from medialab_web.deps import get_client
from medialab_web.rendering import failure_dialog, render
from medialab_web.schemas.errors import GatewayError

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_UNREACHABLE = "Jellyfin, qBittorrent or the gateway is not reachable. Nothing was renamed."
_NO_ANSWER = "The gateway did not answer. Reload the page to see what happened."
_NOTHING_TICKED = "Tick at least one title first."
_RELOAD = {"HX-Refresh": "true"}

ItemIdQuery = Annotated[str | None, Query(pattern=LIBRARY_ITEM_ID_PATTERN)]


def _run_context(run: TidyRun | None) -> dict[str, object]:
    if run is None:
        return {"run": None}
    states = [progress.state for progress in run.titles]
    if run.undoing:
        # Undoing, a title that was never renamed is as good as done.
        left = [s for s in states if s in {TidyState.DONE, *TIDY_UNFINISHED_STATES}]
    else:
        left = [s for s in states if s not in TIDY_DONE_STATES]
    return {
        "run": run,
        "finished": len(states) - len(left),
        "can_continue": bool(left) and not run.running,
        "can_undo": not run.running
        and not run.undoing
        and any(s in {TidyState.DONE, *TIDY_UNFINISHED_STATES} for s in states),
        "halfway": any(s in TIDY_UNFINISHED_STATES for s in states),
        "remarks": [progress for progress in run.titles if progress.detail],
    }


@router.get(TIDY_PATH, response_class=HTMLResponse)
async def tidy_page(
    request: Request, item_id: ItemIdQuery = None, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    last = await client.tidy_run()
    run = _run_context(last.run if last else None)
    context: dict[str, object] = {**run, "titles": [], "left_alone": [], "item_id": item_id}
    if last and last.run and last.run.running:
        # A preview made while files are moving would be out of date at once.
        return render(request, "tidy.html", context)
    found = await client.tidy_preview()
    if isinstance(found, TidyPreview):
        titles = [t for t in found.titles if item_id is None or item_id in t.item_ids]
        context |= {
            "titles": [t for t in titles if not t.left_alone],
            "left_alone": [t for t in titles if t.left_alone],
            "tidy_count": found.tidy_count if item_id is None else None,
        }
    else:
        context["error"] = found.detail if isinstance(found, GatewayError) else _UNREACHABLE
    return render(request, "tidy.html", context)


@router.get(TIDY_PARTIAL_PATH, response_class=HTMLResponse)
async def progress(request: Request, client: OrchestratorClient = _CLIENT) -> Response:
    last = await client.tidy_run()
    if last is None:
        # Leaves what is on the page and asks again.
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    if last.run is None or not last.run.running:
        return Response(headers=_RELOAD)
    return render(request, "partials/tidy_run.html", _run_context(last.run))


def _started(request: Request, result: TidyRun | GatewayError | None) -> Response:
    if result is None:
        return failure_dialog(request, _NO_ANSWER)
    if isinstance(result, GatewayError):
        return failure_dialog(request, result.detail)
    return Response(headers=_RELOAD)


@router.post(TIDY_PATH)
async def start(
    request: Request,
    fingerprints: Annotated[str, Form()] = "",
    client: OrchestratorClient = _CLIENT,
) -> Response:
    """One field with every fingerprint: a form with a field for each title
    would run into the limit on fields with a large library."""
    chosen = fingerprints.split()
    if not chosen:
        return failure_dialog(request, _NOTHING_TICKED, status.HTTP_422_UNPROCESSABLE_CONTENT)
    return _started(request, await client.start_tidy(TidyRunRequest(fingerprints=chosen)))


@router.post(TIDY_CONTINUE_PATH)
async def resume(request: Request, client: OrchestratorClient = _CLIENT) -> Response:
    return _started(request, await client.continue_tidy())


@router.post(TIDY_UNDO_PATH)
async def undo(request: Request, client: OrchestratorClient = _CLIENT) -> Response:
    return _started(request, await client.undo_tidy())
