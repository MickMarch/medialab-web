"""Settings page: one row per setting, save and reset per row."""

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from medialab_web.auth import require_session
from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    APPEARANCE_COOKIE_SECONDS,
    APPEARANCE_PATH,
    DEFAULT_START_PAGE,
    SETTINGS_PATH,
    START_PAGE_COOKIE,
    THEME_COOKIE,
    THEME_MODE_COOKIE,
    StartPage,
    Theme,
    ThemeMode,
)
from medialab_web.deps import get_client
from medialab_web.rendering import failure_dialog, remembered, render
from medialab_web.settings_groups import (
    DEFAULT_SETTINGS_GROUP,
    SettingsGroup,
    group_rows,
    setting_name,
)

router = APIRouter(dependencies=[Depends(require_session)])

_CLIENT = Depends(get_client)
_VALUE_FORM = Form(...)
_THEME_FORM = Form(...)
_MODE_FORM = Form(...)
_START_FORM = Form(None)
_ROW_FRAGMENT = "partials/setting_row.html"


@router.get(SETTINGS_PATH, response_class=HTMLResponse)
async def settings_page(
    request: Request, group: str = DEFAULT_SETTINGS_GROUP, client: OrchestratorClient = _CLIENT
) -> HTMLResponse:
    """One group at a time; an unknown one shows the first."""
    shown = SettingsGroup(group) if group in SettingsGroup else DEFAULT_SETTINGS_GROUP
    rows = None
    if shown is not SettingsGroup.APPEARANCE and (suite := await client.get_settings()):
        rows = group_rows(suite.services, shown)
    return render(request, "settings.html", {"group": shown, "rows": rows})


@router.post(APPEARANCE_PATH)
async def save_appearance(
    request: Request,
    theme: Theme = _THEME_FORM,
    mode: ThemeMode = _MODE_FORM,
    start: StartPage | None = _START_FORM,
) -> RedirectResponse:
    """Kept in this browser's cookies, so each person has their own look."""
    response = RedirectResponse(SETTINGS_PATH, status_code=status.HTTP_303_SEE_OTHER)
    choices = {THEME_COOKIE: theme.value, THEME_MODE_COOKIE: mode.value}
    # The form sends every field, so one left alone is not a choice: a new default
    # should still reach this browser.
    if start is not None and start != remembered(request, START_PAGE_COOKIE, DEFAULT_START_PAGE):
        choices[START_PAGE_COOKIE] = start.value
    for name, value in choices.items():
        response.set_cookie(
            name, value, max_age=APPEARANCE_COOKIE_SECONDS, httponly=True, samesite="lax"
        )
    return response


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
