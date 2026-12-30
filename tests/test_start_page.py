"""Where the web UI opens, and the order of the menu."""

import re

import pytest

from medialab_web.constants import START_PAGE_COOKIE, START_PAGE_PATHS, StartPage


async def test_opens_on_discover_by_default(logged_in):
    response = await logged_in.get("/")
    assert (response.status_code, response.headers["location"]) == (303, "/discover")


@pytest.mark.parametrize("page", list(StartPage))
async def test_opens_on_the_chosen_page(logged_in, page):
    form = {"theme": "slate", "mode": "system", "start": page.value}
    saved = await logged_in.post("/settings/appearance", data=form)
    assert saved.status_code == 303
    response = await logged_in.get("/")
    assert response.headers["location"] == START_PAGE_PATHS[page]
    settings = (await logged_in.get("/settings")).text
    assert f'<option value="{page.value}" selected>' in settings


async def test_a_form_without_the_choice_keeps_it(logged_in):
    form = {"theme": "slate", "mode": "system"}
    await logged_in.post("/settings/appearance", data={**form, "start": "library"})
    await logged_in.post("/settings/appearance", data=form)
    assert (await logged_in.get("/")).headers["location"] == "/library"


async def test_who_chose_jobs_gets_coming_up(logged_in):
    logged_in.cookies.set(START_PAGE_COOKIE, "jobs")
    assert (await logged_in.get("/")).headers["location"] == "/coming-up"
    assert '<option value="watchlist" selected>' in (await logged_in.get("/settings")).text


async def test_an_unknown_choice_opens_discover(logged_in):
    logged_in.cookies.set(START_PAGE_COOKIE, "https://elsewhere.example")
    assert (await logged_in.get("/")).headers["location"] == "/discover"


async def test_saving_only_the_look_chooses_no_start_page(logged_in):
    form = {"theme": "slate", "mode": "system"}
    saved = await logged_in.post("/settings/appearance", data=form)
    assert START_PAGE_COOKIE not in saved.cookies
    text = (await logged_in.get("/settings")).text
    assert 'if (changed !== form.elements.start) { body.delete("start"); }' in text


async def test_the_default_can_be_chosen_again(logged_in):
    form = {"theme": "slate", "mode": "system"}
    for page in ("library", "discover"):
        saved = await logged_in.post("/settings/appearance", data={**form, "start": page})
        assert saved.cookies[START_PAGE_COOKIE] == page


async def test_signed_out_goes_to_login(client):
    assert (await client.get("/")).headers["location"].startswith("/login")


async def test_the_menu(logged_in):
    nav = re.search(
        r"<nav>.*?</nav>", (await logged_in.get("/settings/downloads")).text, re.S
    ).group()
    labels = re.findall(r">([A-Z][\w ]+)</a>", nav)
    assert labels == ["Discover", "Coming Up", "Library", "Settings"]
    assert re.findall(r'<a href="([^"]+)"', nav)[-2:] == ["/notifications", "/search"]
    assert 'aria-label="Search"' in nav


async def test_the_search_icon_is_marked_on_its_page(logged_in):
    text = (await logged_in.get("/search")).text
    assert re.search(r'class="nav-search"[^>]*aria-current="page"', text)
