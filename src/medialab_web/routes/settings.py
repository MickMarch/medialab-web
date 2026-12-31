"""Settings page: one row per setting, save and reset per row."""

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse

from medialab_web.auth import require_admin
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    CREDENTIAL_TITLES,
    SERVICES_PARTIAL_PATH,
    SETTINGS_PATH,
)
from medialab_web.deps import get_client
from medialab_web.rendering import failure_dialog, render
from medialab_web.settings_groups import (
    DEFAULT_SETTINGS_GROUP,
    GROUPS_WITHOUT_ROWS,
    SettingsGroup,
    group_rows,
    setting_name,
)

router = APIRouter(dependencies=[Depends(require_admin)])

_CLIENT = Depends(get_client)
_VALUE_FORM = Form(...)
_ROW_FRAGMENT = "partials/setting_row.html"


@router.get(SETTINGS_PATH, response_class=HTMLResponse)
async def settings_page(
    request: Request, group: str = DEFAULT_SETTINGS_GROUP, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    """One group at a time; an unknown one shows the first."""
    shown = SettingsGroup(group) if group in SettingsGroup else DEFAULT_SETTINGS_GROUP
    rows = None
    if shown not in GROUPS_WITHOUT_ROWS and (suite := await client.get_settings()):
        rows = group_rows(suite.services, shown)
    return render(request, "settings.html", {"group": shown, "rows": rows})


@router.get(SERVICES_PARTIAL_PATH, response_class=HTMLResponse)
async def services(request: Request, client: OrchestratorClient = _CLIENT) -> HTMLResponse:
    context = {"health": await client.health(), "credential_titles": CREDENTIAL_TITLES}
    return render(request, "partials/services.html", context)


@router.put("/settings/{service}/{key}", response_class=HTMLResponse)
async def save_setting(
    request: Request,
    service: str,
    key: str,
    value: str = _VALUE_FORM,
    client: OrchestratorClient = _CLIENT,
) -> HTMLResponse:
    view = await client.set_setting(service, key, value)
    if view is None:
        return failure_dialog(
            request,
            f"{setting_name(key)}: value refused (out of bounds, wrong type, or gateway down).",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    return render(request, _ROW_FRAGMENT, {"service": service, "s": view, "notice": "Saved."})


@router.delete("/settings/{service}/{key}", response_class=HTMLResponse)
async def reset_setting(
    request: Request, service: str, key: str, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    view = await client.reset_setting(service, key)
    if view is None:
        return failure_dialog(
            request, f"{setting_name(key)}: reset failed.", status.HTTP_502_BAD_GATEWAY
        )
    return render(request, _ROW_FRAGMENT, {"service": service, "s": view, "notice": "Reset."})
