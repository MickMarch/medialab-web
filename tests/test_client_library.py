"""What the library and notification calls send, and what they make of the answer."""

import json

import httpx
import pytest
from medialab_contracts import LibraryPlansRequest

from medialab_web.client import OrchestratorClient


@pytest.fixture
async def gateway():
    """A client whose gateway answers ``answer`` and keeps the requests."""
    client = OrchestratorClient(base_url="http://gateway", api_key="k")
    await client._http.aclose()
    client.requests, client.answer = [], httpx.Response(200, json={})

    def handle(request):
        client.requests.append(request)
        if isinstance(client.answer, Exception):
            raise client.answer
        return client.answer

    client._http = httpx.AsyncClient(
        transport=httpx.MockTransport(handle), base_url="http://gateway"
    )
    yield client
    await client.close()


async def test_the_library_comes_with_its_details(gateway):
    gateway.answer = httpx.Response(200, json={"titles": []})
    assert (await gateway.list_library()).titles == []
    assert str(gateway.requests[0].url) == "http://gateway/api/v1/library?details=true"


async def test_plans_for_several_titles(gateway):
    gateway.answer = httpx.Response(200, json={"plans": []})
    request = LibraryPlansRequest(item_ids=["a" * 32, "b" * 32])
    assert (await gateway.library_deletion_plans(request)).plans == []
    sent = gateway.requests[0]
    assert (sent.method, sent.url.path) == ("POST", "/api/v1/library/deletion-plans")
    assert json.loads(sent.content) == {"item_ids": ["a" * 32, "b" * 32]}


async def test_the_count_and_the_seen_call(gateway):
    gateway.answer = httpx.Response(200, json={"new": 3})
    assert await gateway.new_notifications() == 3
    gateway.answer = httpx.Response(204)
    await gateway.notifications_seen(7)
    assert [r.url.path for r in gateway.requests] == [
        "/api/v1/notifications/count",
        "/api/v1/notifications/seen",
    ]
    assert json.loads(gateway.requests[1].content) == {"up_to": 7}


@pytest.mark.parametrize("answer", [httpx.ConnectError("down"), httpx.Response(500, json={})])
async def test_a_gateway_that_is_down_costs_the_page_nothing(gateway, answer):
    gateway.answer = answer
    assert await gateway.new_notifications() == 0
    assert await gateway.notifications() is None
    await gateway.notifications_seen(7)
