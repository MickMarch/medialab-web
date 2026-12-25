"""Settings > Maintenance: the service health and the upkeep tools."""

from unittest.mock import AsyncMock

import pytest
from medialab_contracts import CREDENTIAL_JELLYFIN_API_KEY, CredentialState, CredentialStatus

from medialab_web.schemas.system import DownstreamHealth

PAGE = "/settings?group=maintenance"
SERVICES = "/partials/services"
TOOLS = ("/library/tidy", "/library/leftovers")


async def test_the_tools_are_on_maintenance_with_what_they_do(logged_in):
    text = (await logged_in.get(PAGE)).text
    for path in TOOLS:
        assert f'href="{path}"' in text
    assert "Renames files and folders" in text and "belong to nothing anymore" in text
    assert f'hx-get="{SERVICES}"' in text


async def test_it_opens_without_the_gateway(logged_in, mock_client):
    mock_client.get_settings = AsyncMock(return_value=None)
    text = (await logged_in.get(PAGE)).text
    assert "Could not load settings" not in text
    mock_client.get_settings.assert_not_awaited()


async def test_the_library_has_no_tools(logged_in, mock_client):
    mock_client.list_library = AsyncMock(return_value=None)
    text = (await logged_in.get("/library")).text
    for path in TOOLS:
        assert path not in text


@pytest.mark.parametrize("path", TOOLS)
async def test_a_tool_leads_back(logged_in, mock_client, path):
    for call in ("tidy_run", "tidy_preview", "leftovers"):
        setattr(mock_client, call, AsyncMock(return_value=None))
    assert f'href="{PAGE}"' in (await logged_in.get(path)).text


async def test_services_that_are_up(logged_in):
    text = (await logged_in.get(SERVICES)).text
    assert "torrent-downloader" in text and "medialab-jellyfin" in text
    assert 'class="badge ok">bound<' in text and "badge bad" not in text


async def test_services_that_are_down(logged_in, mock_client):
    mock_client.health.return_value = mock_client.health.return_value.model_copy(
        update={
            "downstream": DownstreamHealth(torrent_downloader=True, medialab_jellyfin=False),
            "vpn_interface_bound": False,
        }
    )
    text = (await logged_in.get(SERVICES)).text
    assert text.count('class="badge bad">down<') == 1
    assert 'class="badge bad">not bound<' in text


async def test_services_list_the_keys(logged_in, mock_client):
    keys = {CREDENTIAL_JELLYFIN_API_KEY: CredentialState(status=CredentialStatus.OK)}
    mock_client.health.return_value = mock_client.health.return_value.model_copy(
        update={"credentials": keys}
    )
    text = (await logged_in.get(SERVICES)).text
    assert "Jellyfin API key" in text and 'class="badge ok">ok<' in text


async def test_services_without_the_gateway(logged_in, mock_client):
    mock_client.health = AsyncMock(return_value=None)
    assert "Gateway unreachable" in (await logged_in.get(SERVICES)).text
