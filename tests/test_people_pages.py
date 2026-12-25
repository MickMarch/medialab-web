"""Title pages, person pages, the card's cast row and people search
(MickMarch/medialab#191)."""

from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    CastMember,
    CreditKind,
    CreditSort,
    CrewMember,
    ImageSize,
    MediaType,
    PeopleSearchResponse,
    PersonCredit,
    PersonCreditsPage,
    PersonHit,
    TitleDetail,
    WatchlistKind,
    image_url,
)

from medialab_web.constants import (
    CAST_ROW_MAX,
    DOWNLOAD_MORE_LABEL,
    IN_LIBRARY_LABEL,
    SEARCH_MODE_COOKIE,
    SEE_ALL_CAST_LABEL,
    SearchMode,
)

MOVIE_ID = 693134
PERSON_ID = 31
HX = {"HX-Request": "true"}


def _cast(count: int) -> list[CastMember]:
    return [
        CastMember(
            person_id=1000 + n,
            name=f"Actor {n}",
            character=f"Role {n}",
            order=n,
            profile_path=f"/p{n}.jpg" if n else None,
        )
        for n in range(count)
    ]


def _title(**kw) -> TitleDetail:
    base = {
        "media_type": MediaType.MOVIE,
        "tmdb_id": MOVIE_ID,
        "title": "Dune: Part Two",
        "year": "2024",
        "tagline": "Long live the fighters.",
        "overview": "Paul unites with the Fremen.",
        "genres": ["Science Fiction", "Adventure"],
        "runtime_minutes": 167,
        "certification": "PG-13",
        "backdrop_path": "/back.jpg",
        "production_companies": ["Legendary Pictures"],
        "budget": 190000000,
        "key_crew": [
            CrewMember(person_id=137427, name="Denis Villeneuve", job="Director / Screenplay"),
            CrewMember(person_id=947, name="Hans Zimmer", job="Original Music Composer"),
        ],
        "cast": _cast(20),
        "crew": [
            CrewMember(
                person_id=137427, name="Denis Villeneuve", job="Director", department="Directing"
            ),
            CrewMember(person_id=5, name="Joe Walker", job="Editor", department="Editing"),
        ],
        "in_library": True,
        "on_watchlist": True,
        "watchlist_kind": WatchlistKind.SAVED,
    }
    return TitleDetail(**{**base, **kw})


def _credit(tmdb_id: int, title: str, media_type: MediaType = MediaType.MOVIE) -> PersonCredit:
    return PersonCredit(
        media_type=media_type, tmdb_id=tmdb_id, title=title, year="1994", roles="Forrest Gump"
    )


def _person_page(**kw) -> PersonCreditsPage:
    base = {
        "person_id": PERSON_ID,
        "name": "Tom Hanks",
        "profile_path": "/hanks.jpg",
        "biography": "An American actor.",
        "birthday": "1956-07-09",
        "place_of_birth": "Concord, California, USA",
        "known_for_department": "Acting",
        "credits": [_credit(13, "Forrest Gump"), _credit(4, "Band of Brothers", MediaType.SHOW)],
        "total": 25,
        "page": 1,
        "page_size": 10,
        "sort": CreditSort.POPULAR,
        "kind": CreditKind.ALL,
    }
    return PersonCreditsPage(**{**base, **kw})


@pytest.fixture
def people_client(mock_client):
    mock_client.title_detail = AsyncMock(return_value=_title())
    mock_client.person_page = AsyncMock(return_value=_person_page())
    mock_client.search_people = AsyncMock(
        return_value=PeopleSearchResponse(
            results=[
                PersonHit(
                    person_id=PERSON_ID,
                    name="Tom Hanks",
                    profile_path="/hanks.jpg",
                    known_for_department="Acting",
                    known_for=["Forrest Gump", "Toy Story"],
                )
            ],
            page=1,
            total_pages=2,
            total_results=30,
        )
    )
    return mock_client


# --- title page ---


async def test_title_page_renders_details_people_and_actions(logged_in, people_client):
    response = await logged_in.get(f"/titles/movie/{MOVIE_ID}")
    assert response.status_code == 200
    text = response.text
    assert "Dune: Part Two" in text and "Long live the fighters." in text
    assert "PG-13" in text and "Science Fiction" in text and "Legendary Pictures" in text
    assert IN_LIBRARY_LABEL in text
    assert "Denis Villeneuve" in text and "Hans Zimmer" in text
    assert 'href="/people/137427"' in text
    assert image_url("/back.jpg", ImageSize.BACKDROP) in text
    assert 'hx-get="/partials/search/torrents"' in text
    assert "download-slot" in text and "watchlist-actions" in text
    people_client.title_detail.assert_awaited_once_with(MediaType.MOVIE, MOVIE_ID)


async def test_title_page_cast_strip_then_everyone_behind_see_all(logged_in, people_client):
    text = (await logged_in.get(f"/titles/movie/{MOVIE_ID}")).text
    strip, _, rest = text.partition("<details")
    assert f"Actor {CAST_ROW_MAX - 1}<" in strip
    assert f"Actor {CAST_ROW_MAX}<" not in strip
    assert f"{SEE_ALL_CAST_LABEL} (20)" in rest and "Actor 19" in rest
    assert "Directing" in rest and "Editing" in rest and "Joe Walker" in rest


async def test_title_page_groups_key_crew_by_job(logged_in, people_client):
    people_client.title_detail.return_value = _title(
        key_crew=[
            CrewMember(person_id=1, name="Mary Parent", job="Producer"),
            CrewMember(person_id=2, name="Hans Zimmer", job="Composer"),
            CrewMember(person_id=3, name="Cale Boyter", job="Producer"),
        ],
        crew=[],
    )
    text = (await logged_in.get(f"/titles/movie/{MOVIE_ID}")).text
    assert text.count("<dt>Producer</dt>") == 1
    assert text.index("Mary Parent") < text.index("Cale Boyter") < text.index("Hans Zimmer")


async def test_title_page_puts_the_action_before_the_story_and_people(logged_in, people_client):
    text = (await logged_in.get(f"/titles/movie/{MOVIE_ID}")).text
    order = ["<h1", 'hx-get="/partials/search/torrents"', "Paul unites", "Actor 0", "Legendary"]
    positions = [text.index(marker) for marker in order]
    assert positions == sorted(positions)


async def test_title_page_show_links_to_browse(logged_in, people_client):
    show = _title(media_type=MediaType.SHOW, tmdb_id=97546)
    people_client.title_detail.return_value = show
    text = (await logged_in.get("/titles/show/97546")).text
    assert DOWNLOAD_MORE_LABEL in text and 'hx-get="/partials/search/scope"' not in text
    people_client.title_detail.return_value = show.model_copy(update={"in_library": False})
    text = (await logged_in.get("/titles/show/97546")).text
    assert 'href="/shows/97546"' in text
    assert 'hx-get="/partials/search/scope"' in text


async def test_title_page_unreachable_says_so(logged_in, people_client):
    people_client.title_detail.return_value = None
    response = await logged_in.get(f"/titles/movie/{MOVIE_ID}")
    assert response.status_code == 200
    assert "Could not load" in response.text


# --- the card's cast row ---


async def test_cast_row_shows_top_billed_with_characters(logged_in, people_client):
    response = await logged_in.get(f"/partials/titles/movie/{MOVIE_ID}/cast")
    text = response.text
    assert response.status_code == 200
    assert "Actor 0" in text and "Role 0" in text
    assert f"Actor {CAST_ROW_MAX - 1}<" in text
    assert f"Actor {CAST_ROW_MAX}<" not in text
    assert 'href="/people/1001"' in text
    assert image_url("/p1.jpg", ImageSize.PROFILE) in text


async def test_cast_row_glides_to_a_column_without_css_snapping(logged_in, people_client):
    page = (await logged_in.get("/search")).text
    assert 'addEventListener("scrollend"' in page and 'matches(".cast-row")' in page
    assert "scroll-snap" not in (await logged_in.get("/static/app.css")).text


async def test_cast_row_is_empty_when_the_title_fails(logged_in, people_client):
    people_client.title_detail.return_value = None
    response = await logged_in.get(f"/partials/titles/movie/{MOVIE_ID}/cast")
    assert response.status_code == 200
    assert response.text.strip() == ""


async def test_detail_card_links_to_page_and_loads_cast(logged_in, people_client):
    params = {"tmdb_id": MOVIE_ID, "media_type": "movie", "title": "Dune: Part Two"}
    text = (await logged_in.get("/partials/discover/detail", params=params)).text
    assert f'href="/titles/movie/{MOVIE_ID}"' in text
    assert f'hx-get="/partials/titles/movie/{MOVIE_ID}/cast"' in text


# --- person page ---


async def test_person_page_renders_bio_and_first_page(logged_in, people_client):
    response = await logged_in.get(f"/people/{PERSON_ID}")
    assert response.status_code == 200
    text = response.text
    assert "Tom Hanks" in text and "An American actor." in text and "Concord" in text
    assert "Forrest Gump" in text and "Band of Brothers" in text
    for size in (10, 20, 50):
        assert f'<option value="{size}"' in text
    assert "<html" in text
    assert "Born July 9, 1956" in text
    people_client.person_page.assert_awaited_once_with(
        PERSON_ID, page=1, page_size=10, sort=CreditSort.POPULAR, kind=CreditKind.ALL
    )


async def test_person_page_forwards_controls_and_htmx_gets_the_partial(logged_in, people_client):
    params = {"page": 2, "page_size": 20, "sort": "newest", "kind": "show"}
    response = await logged_in.get(f"/people/{PERSON_ID}", params=params, headers=HX)
    assert "<html" not in response.text
    assert "Forrest Gump" in response.text
    people_client.person_page.assert_awaited_once_with(
        PERSON_ID, page=2, page_size=20, sort=CreditSort.NEWEST, kind=CreditKind.SHOW
    )


async def test_person_page_unknown_page_size_falls_back(logged_in, people_client):
    await logged_in.get(f"/people/{PERSON_ID}", params={"page_size": 7})
    assert people_client.person_page.await_args.kwargs["page_size"] == 10


async def test_person_page_pager(logged_in, people_client):
    text = (await logged_in.get(f"/people/{PERSON_ID}")).text
    assert "page=2" in text
    assert "Page 1 of 3" in text


async def test_person_credit_opens_the_detail_card(logged_in, people_client):
    text = (await logged_in.get(f"/people/{PERSON_ID}")).text
    assert 'hx-get="/partials/discover/detail"' in text
    assert 'href="/titles/movie/13"' in text


async def test_person_page_unreachable_says_so(logged_in, people_client):
    people_client.person_page.return_value = None
    response = await logged_in.get(f"/people/{PERSON_ID}")
    assert "Could not load" in response.text


# --- search toggle ---


async def test_people_search_renders_tiles(logged_in, people_client):
    response = await logged_in.get(
        "/partials/search", params={"query": "hanks", "mode": SearchMode.PEOPLE.value}
    )
    text = response.text
    assert 'href="/people/31"' in text and "Tom Hanks" in text
    assert "Forrest Gump" in text and "Acting" in text
    assert "page=2" in text
    people_client.search_people.assert_awaited_once_with("hanks", 1)
    assert response.cookies.get(SEARCH_MODE_COOKIE) == SearchMode.PEOPLE.value


async def test_titles_mode_uses_title_search(logged_in, people_client):
    people_client.search_tmdb = AsyncMock(return_value=None)
    await logged_in.get("/partials/search", params={"query": "dune", "mode": "titles"})
    people_client.search_tmdb.assert_awaited_once_with("dune")
    people_client.search_people.assert_not_awaited()


async def test_search_page_has_toggle_and_remembers_mode(logged_in, people_client):
    text = (await logged_in.get("/search")).text
    assert 'name="mode"' in text and 'value="people"' in text
    logged_in.cookies.set(SEARCH_MODE_COOKIE, SearchMode.PEOPLE.value)
    text = (await logged_in.get("/search")).text
    assert 'value="people" selected' in text


async def test_people_search_failure_shows_error(logged_in, people_client):
    people_client.search_people.return_value = None
    response = await logged_in.get("/partials/search", params={"query": "x", "mode": "people"})
    assert "failed" in response.text.lower()


async def test_person_partial_failure_is_a_fragment(logged_in, people_client):
    people_client.person_page.return_value = None
    response = await logged_in.get(f"/people/{PERSON_ID}", headers=HX)
    assert response.status_code == 200
    assert "<html" not in response.text
    assert "Could not load" in response.text


async def test_history_restore_gets_the_full_page(logged_in, people_client):
    headers = {**HX, "HX-History-Restore-Request": "true"}
    response = await logged_in.get(f"/people/{PERSON_ID}", headers=headers)
    assert "<html" in response.text
    assert response.headers["Vary"] == "HX-Request"


async def test_person_credits_show_watchlist_badge(logged_in, people_client):
    saved = _credit(13, "Forrest Gump").model_copy(
        update={"on_watchlist": True, "watchlist_kind": WatchlistKind.FOLLOWING}
    )
    people_client.person_page.return_value = _person_page(credits=[saved])
    text = (await logged_in.get(f"/people/{PERSON_ID}")).text
    assert 'class="badge following"' in text


async def test_person_credits_are_rows_with_the_role(logged_in, people_client):
    text = (await logged_in.get(f"/people/{PERSON_ID}")).text
    assert text.count('class="title-row"') == 2
    assert 'hx-target="closest .title-row"' in text


async def test_sign_out_is_on_the_settings_page_only(logged_in, people_client):
    assert 'action="/logout"' in (await logged_in.get("/settings")).text
    assert 'action="/logout"' not in (await logged_in.get("/search")).text
