"""What a general user sees and may open. The gateway refuses the rest too."""

from unittest.mock import AsyncMock

import pytest
from fastapi.routing import APIRoute
from medialab_contracts import AddedBy, Caller, ComingUpResponse, Role, UpcomingResponse

from medialab_web.auth import Visitor, require_admin
from medialab_web.routes import (
    coming_up,
    discover,
    household,
    jobs,
    leftovers,
    library,
    messages,
    notifications,
    pages,
    people,
    profile,
    quick_add,
    search,
    settings,
    shows,
    tidy,
    trailers,
    watchlist,
)
from medialab_web.schemas.errors import NotAllowedError
from tests.conftest import ALEX_ID, make_person

ROUTERS = [
    r.router
    for r in (
        coming_up,
        discover,
        household,
        jobs,
        leftovers,
        library,
        messages,
        notifications,
        pages,
        people,
        profile,
        quick_add,
        search,
        settings,
        shows,
        tidy,
        trailers,
        watchlist,
    )
]
# Everything a general user may change or start. A new address is an admin's
# until it is named here, or the test below fails.
GENERAL_CHANGES = {
    ("POST", "/login"),
    ("POST", "/login/emergency"),
    ("POST", "/logout"),
    ("POST", "/logout/everywhere"),
    ("POST", "/profile/look"),
    ("POST", "/profile/name"),
    ("PUT", "/profile/picture"),
    ("DELETE", "/profile/picture"),
    ("PUT", "/partials/profile/messages"),
    ("DELETE", "/partials/profile/messages"),
    ("DELETE", "/partials/coming-up/{media_type}/{tmdb_id}"),
    # The gateway decides by the item.
    ("POST", "/partials/coming-up/attention/{item_id}/{action}"),
    ("POST", "/partials/coming-up/{media_type}/{tmdb_id}/attention/{action}"),
    ("POST", "/partials/library/{item_id}/done-with"),
    ("POST", "/partials/quick-add"),
    # Only what they just added.
    ("DELETE", "/partials/quick-add"),
    ("POST", "/notifications/seen"),
    ("POST", "/partials/watchlist/add-show"),
    ("POST", "/partials/watchlist/follow/now"),
    ("POST", "/partials/watchlist/keep-adding"),
    # Only what they added; the gateway knows who added it.
    ("DELETE", "/partials/watchlist"),
    ("DELETE", "/partials/watchlist/{tmdb_id}/episodes/{season}/{episode}/submission"),
    ("POST", "/partials/watchlist/movie/{tmdb_id}/retry"),
    ("POST", "/partials/watchlist/{media_type}/{tmdb_id}/follow/check"),
}


def _routes():
    for router in ROUTERS:
        for route in router.routes:
            assert isinstance(route, APIRoute)
            is_admin = any(d.call is require_admin for d in route.dependant.dependencies)
            for method in route.methods - {"HEAD"}:
                yield method, route.path, is_admin


ADMIN_ROUTES = sorted((m, p) for m, p, is_admin in _routes() if is_admin)


def test_every_change_is_an_admins_unless_named():
    open_changes = {(m, p) for m, p, is_admin in _routes() if not is_admin and m != "GET"}
    assert open_changes == GENERAL_CHANGES


@pytest.mark.parametrize(("method", "path"), ADMIN_ROUTES)
async def test_a_general_user_is_refused_every_admin_address(general, mock_client, method, path):
    values = dict.fromkeys(("person_id", "job_id", "run_id", "item_id"), ALEX_ID)
    names = {part[1:-1] for part in path.split("/") if part.startswith("{")}
    address = path.format(**{n: values.get(n, "1") for n in names})
    page = await general.request(method, address)
    assert page.status_code == 403 and "Only an admin" in page.text
    fragment = await general.request(method, address, headers={"HX-Request": "true"})
    assert "Only for an admin" in fragment.text


async def test_a_general_user_sees_no_way_to_settings(general, mock_client):
    mock_client.list_library = AsyncMock(return_value=None)
    not_out = UpcomingResponse(releases=[], undated=[])
    mock_client.coming_up = AsyncMock(return_value=ComingUpResponse(not_out=not_out))
    for path in ("/library", "/search", "/profile", "/coming-up"):
        text = (await general.get(path)).text
        assert 'href="/settings' not in text and "/partials/credentials" not in text
        assert "Clear search cache" not in text and "library-bulk" not in text


def test_who_added_it_decides_about_it():
    alex = Visitor("s", Caller(person=make_person(), name="Alex", role=Role.GENERAL))
    mine, theirs = AddedBy(id=ALEX_ID, name="Alex"), AddedBy(id="b" * 32, name="Sam")
    assert alex.may_change(mine) and not alex.may_change(theirs) and not alex.may_change(None)
    admin = Visitor("e", Caller(role=Role.ADMIN))
    assert admin.may_change(theirs) and admin.may_change(None) and not admin.added(None)


async def test_only_an_admin_keeps_a_title_for_news(general, mock_client):
    form = {"media_type": "movie", "tmdb_id": "1", "title": "Dune", "level": "updates"}
    mock_client.add_to_watchlist = AsyncMock()
    assert (await general.post("/partials/watchlist/follow/now", data=form)).status_code == 403
    mock_client.add_to_watchlist.assert_not_awaited()


async def test_a_refusal_says_who_added_it(general, mock_client):
    why = "Sam added this title, so only they or an admin can change it."
    mock_client.remove_from_watchlist = AsyncMock(side_effect=NotAllowedError(why))
    response = await general.request(
        "DELETE",
        "/partials/watchlist?media_type=movie&tmdb_id=1&title=Dune",
        headers={"HX-Request": "true"},
    )
    assert response.status_code == 403 and why in response.text
