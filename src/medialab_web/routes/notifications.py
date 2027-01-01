"""The notification centre: news about followed titles and finished downloads."""

from datetime import datetime, timedelta
from itertools import groupby
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, Response, status
from fastapi.responses import HTMLResponse
from medialab_contracts import Notification, NotificationKind

from medialab_web.auth import require_session
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    BELL_PARTIAL_PATH,
    NOTIFICATIONS_PATH,
    NOTIFICATIONS_SEEN_PATH,
    NotificationView,
)
from medialab_web.deps import get_client
from medialab_web.releases import local_today
from medialab_web.rendering import render

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_YESTERDAY = timedelta(days=1)


def _is_in(view: NotificationView, update: Notification) -> bool:
    if view is NotificationView.ALL:
        return True
    return (update.kind is NotificationKind.READY) == (view is NotificationView.READY)


def _heading(moment: datetime) -> str:
    day, today = moment.astimezone().date(), local_today()
    if day >= today:
        return "Today"
    return "Yesterday" if day == today - _YESTERDAY else "Earlier"


@router.get(NOTIFICATIONS_PATH, response_class=HTMLResponse)
async def notifications_page(
    request: Request,
    view: NotificationView = NotificationView.ALL,
    seen_before: int | None = None,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    """``seen_before`` keeps what was new marked while switching between views."""
    response = await client.notifications()
    groups, newest = None, None
    if response is not None:
        updates = response.notifications
        newest = max((u.id for u in updates), default=None)
        if seen_before is None:
            seen_before = max(
                (one.id for u in updates for one in (u, *u.parts) if not one.is_new), default=0
            )
        shown = [u for u in updates if _is_in(view, u)]
        groups = [
            (day, list(some)) for day, some in groupby(shown, lambda u: _heading(u.created_at))
        ]
    return render(
        request,
        "notifications.html",
        {"groups": groups, "view": view, "seen_before": seen_before, "newest": newest},
    )


@router.post(NOTIFICATIONS_SEEN_PATH, status_code=status.HTTP_204_NO_CONTENT)
async def notifications_seen(
    up_to: Annotated[int, Form(ge=0)], client: OrchestratorClient = _CLIENT
) -> Response:
    await client.notifications_seen(up_to)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(BELL_PARTIAL_PATH, response_class=HTMLResponse)
async def bell(request: Request, client: OrchestratorClient = _CLIENT) -> HTMLResponse:
    return render(request, "partials/bell.html", {"new": await client.new_notifications()})
