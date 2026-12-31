"""Names offered under the search box while typing."""

from unittest.mock import AsyncMock

import pytest
from medialab_contracts import MediaType, Suggestion, SuggestionsResponse, SuggestKind

from medialab_web import rendering
from medialab_web.constants import SEARCH_MODE_COOKIE
from medialab_web.constants import SUGGEST_PARTIAL_PATH as SUGGEST

ARMAGEDDON = Suggestion(media_type=MediaType.MOVIE, tmdb_id=95, name="Armageddon", year="1998")
ZENDAYA = Suggestion(tmdb_id=505710, name="Zendaya")


def _found(*names: Suggestion) -> AsyncMock:
    return AsyncMock(return_value=SuggestionsResponse(suggestions=list(names)))


async def test_each_name_links_to_its_page(logged_in, mock_client):
    mock_client.suggest = _found(ARMAGEDDON, ZENDAYA)
    text = (await logged_in.get(SUGGEST, params={"query": "arma"})).text
    assert 'href="/titles/movie/95"' in text and "Movie · 1998" in text
    assert 'href="/people/505710"' in text and "Person" in text
    assert 'id="suggestion-1"' in text and 'id="suggestion-2"' in text


@pytest.mark.parametrize(
    ("chosen", "kind"),
    [
        ({"mode": "titles"}, SuggestKind.TITLES),
        ({"mode": "shows"}, SuggestKind.SHOWS),
        ({"mode": "people"}, SuggestKind.PEOPLE),
        ({}, SuggestKind.TITLES),
    ],
)
async def test_only_the_kind_that_is_chosen(logged_in, mock_client, chosen, kind):
    mock_client.suggest = _found()
    response = await logged_in.get(SUGGEST, params={"query": " arma ", **chosen})
    mock_client.suggest.assert_awaited_once_with("arma", kind)
    assert response.cookies.get(SEARCH_MODE_COOKIE) == kind.value


@pytest.mark.parametrize("query", ["ar ", "a" * 101])
async def test_a_text_of_the_wrong_length_asks_nobody(logged_in, mock_client, query):
    mock_client.suggest = _found(ARMAGEDDON)
    response = await logged_in.get(SUGGEST, params={"query": query})
    assert response.status_code == 200 and "option" not in response.text
    mock_client.suggest.assert_not_awaited()


async def test_a_gateway_that_fails_shows_nothing(logged_in, mock_client):
    mock_client.suggest = AsyncMock(return_value=None)
    response = await logged_in.get(SUGGEST, params={"query": "arma"})
    assert response.status_code == 200 and not response.text.strip()


async def test_a_name_cannot_carry_markup(logged_in, mock_client):
    mock_client.suggest = _found(Suggestion(tmdb_id=1, name="<b>x</b>"))
    assert "<b>" not in (await logged_in.get(SUGGEST, params={"query": "xxx"})).text


async def test_a_login_is_needed(client, mock_client):
    mock_client.suggest = _found(ARMAGEDDON)
    response = await client.get(SUGGEST, params={"query": "arma"})
    assert response.status_code != 200 and "Armageddon" not in response.text


async def test_the_search_page_carries_what_the_script_needs(logged_in):
    text = (await logged_in.get("/search")).text
    assert f'data-suggest-path="{SUGGEST}"' in text and 'data-suggest-min-length="3"' in text
    assert 'aria-controls="suggestions"' in text and 'id="suggestions"' in text
    url = rendering.static_url(rendering.SUGGEST_SCRIPT_NAME)
    assert f'<script src="{url}">' in text
    assert (await logged_in.get(url)).status_code == 200


async def test_a_show_that_shares_its_name_has_its_country(logged_in, mock_client):
    office = Suggestion(
        media_type=MediaType.SHOW, tmdb_id=2996, name="The Office", year="2001", country="UK"
    )
    mock_client.suggest = _found(office)
    text = (await logged_in.get(SUGGEST, params={"query": "the office"})).text
    assert "Show · UK · 2001" in text
