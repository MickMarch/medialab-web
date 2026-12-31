"""Settings are shown by what they do, and none can disappear."""

from unittest.mock import AsyncMock

import pytest
from medialab_contracts import SettingSource, SettingView, SuiteSettingsResponse

from medialab_web.settings_groups import (
    SETTING_SOURCE_LABELS,
    SETTINGS_GROUP_LABELS,
    SettingsGroup,
    group_rows,
    setting_name,
)


def _view(key: str) -> SettingView:
    return SettingView(
        key=key, value=1, default=1, source="default", type="int", description="d", applies="now"
    )


SERVICES = {
    "torrent-downloader": [_view("search_concurrency"), _view("minimum_seeders")],
    "medialab-orchestrator": [
        _view("brand_new"),
        _view("web_address"),
        _view("preferred_resolution"),
        _view("follow_delay_hours"),
    ],
}


def test_every_setting_is_in_exactly_one_group():
    shown = [view.key for group in SettingsGroup for _, view in group_rows(SERVICES, group)]
    assert sorted(shown) == sorted(view.key for views in SERVICES.values() for view in views)


def test_every_source_has_a_label():
    assert set(SETTING_SOURCE_LABELS) == set(SettingSource)


def test_rows_of_two_services_are_in_the_named_order():
    rows = group_rows(SERVICES, SettingsGroup.DOWNLOADS)
    assert [(service, view.key) for service, view in rows] == [
        ("medialab-orchestrator", "preferred_resolution"),
        ("torrent-downloader", "minimum_seeders"),
    ]


def test_a_setting_nobody_named_is_last_under_system_by_its_key():
    assert group_rows(SERVICES, SettingsGroup.SYSTEM)[-1][1].key == "brand_new"
    assert setting_name("brand_new") == "brand_new"


@pytest.mark.parametrize("group", SettingsGroup)
async def test_each_group_has_its_own_address(logged_in, mock_client, group):
    suite = SuiteSettingsResponse(status="success", services=SERVICES)
    mock_client.get_settings = AsyncMock(return_value=suite)
    text = (await logged_in.get("/settings", params={"group": group.value})).text
    assert text.count("aria-current=") - text.count('aria-current="page">Settings') == 1
    assert f'aria-current="page">{SETTINGS_GROUP_LABELS[group]}</a>' in text
    for service, views in SERVICES.items():
        for view in views:
            here = any(view is row for _, row in group_rows(SERVICES, group))
            assert (f'id="setting-{service}-{view.key}"' in text) is here
    assert ('name="theme"' in text) is False
    assert ('hx-get="/partials/people"' in text) is (group is SettingsGroup.PEOPLE)
    assert ('hx-get="/partials/messages"' in text) is (group is SettingsGroup.DISCORD)


async def test_an_old_link_to_a_section_is_sent_to_its_group(logged_in):
    for group in ("people", "discord"):
        text = (await logged_in.get("/settings", params={"group": group})).text
        assert '{"bot-people": "people", "messages": "discord"}' in text


async def test_an_unknown_group_shows_the_first(logged_in):
    response = await logged_in.get("/settings", params={"group": "nonsense"})
    assert response.status_code == 200 and "/partials/people" in response.text


async def test_a_row_shows_the_plain_name_and_the_key(logged_in, mock_client):
    mock_client.set_setting = AsyncMock(return_value=_view("web_address"))
    text = (await logged_in.put("/settings/s/web_address", data={"value": "x"})).text
    assert "<strong>Address of this page</strong>" in text and "<code>web_address</code>" in text
