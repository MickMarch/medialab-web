"""Sorting and filtering the Library page."""

import re
from datetime import datetime
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import LibraryTitle, LibraryTitlesResponse, MediaType

from medialab_web.library_filters import LibraryQuery, choices_of


def _title(name, media_type=MediaType.MOVIE, **fields):
    return LibraryTitle(
        item_id=f"{abs(hash(name)):032x}", title=name, media_type=media_type, path="x", **fields
    )  # fmt: skip


DUNE = _title(
    "Dune", year=2021, size_bytes=30, rating=7.8, runtime_minutes=155, resolution="4K",
    genres=["Science Fiction", "Adventure"], people=["Zendaya", "Denis Villeneuve"],
    is_watched=True, added_at=datetime(2026, 1, 1),
)  # fmt: skip
ALIEN = _title(
    "Alien", year=1979, size_bytes=10, rating=8.2, runtime_minutes=90, resolution="1080p",
    genres=["Science Fiction", "Horror"], people=["Sigourney Weaver"],
    is_watched=False, added_at=datetime(2026, 3, 1),
)  # fmt: skip
SILO = _title(
    "Silo", MediaType.SHOW, year=2023, size_bytes=20, rating=8.0, resolution="1080p",
    genres=["Sci-Fi & Fantasy", "Drama"], people=["Rebecca Ferguson"],
    is_watched=False, is_ended=False, added_at=datetime(2026, 2, 1),
)  # fmt: skip
LOKI = _title(
    "Loki", MediaType.SHOW, year=2021, size_bytes=5, rating=8.1, resolution="720p",
    genres=["Action & Adventure"], people=["Zendaya"], is_watched=True, is_ended=True,
    added_at=datetime(2026, 4, 1),
)  # fmt: skip
BARE = _title("Bare")
EVERYTHING = [BARE, SILO, DUNE, LOKI, ALIEN]


def _names(**query):
    return [t.title for t in LibraryQuery.model_validate(query).apply(EVERYTHING)]


@pytest.mark.parametrize(
    ("sort", "order"),
    [
        ("newest", ["Loki", "Alien", "Silo", "Dune"]),
        ("largest", ["Dune", "Silo", "Alien", "Loki"]),
        ("year", ["Silo", "Dune", "Loki", "Alien"]),
        ("rating", ["Alien", "Loki", "Silo", "Dune"]),
    ],
)
def test_a_title_without_the_value_is_last_both_ways(sort, order):
    assert _names(sort=sort) == [*order, "Bare"]
    # Titles with the same value stay in order of name.
    turned = ["Alien", "Dune", "Loki", "Silo"] if sort == "year" else order[::-1]
    assert _names(sort=sort, reverse=True) == [*turned, "Bare"]


def test_by_name_and_by_length():
    assert _names() == ["Alien", "Bare", "Dune", "Loki", "Silo"]
    assert _names(reverse=True) == ["Silo", "Loki", "Dune", "Bare", "Alien"]
    assert _names(sort="length", media_type="movie") == ["Alien", "Dune", "Bare"]
    assert _names(sort="length", media_type="movie", reverse=True) == ["Dune", "Alien", "Bare"]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ({"genre": ["Science Fiction"]}, ["Alien", "Dune", "Silo"]),
        ({"genre": ["Adventure"]}, ["Dune", "Loki"]),
        ({"genre": ["", "Adventure"]}, ["Dune", "Loki"]),
        ({"genre": ["Science Fiction", "Adventure"]}, ["Dune"]),
        ({"person": ["Zendaya"]}, ["Dune", "Loki"]),
        ({"person": ["Zendaya", "Denis Villeneuve"]}, ["Dune"]),
        ({"watched": "yes"}, ["Dune", "Loki"]),
        ({"watched": "no"}, ["Alien", "Silo"]),
        ({"quality": ["4K", "720p"]}, ["Dune", "Loki"]),
        ({"year_from": "2021"}, ["Dune", "Loki", "Silo"]),
        ({"year_to": "2021"}, ["Alien", "Dune", "Loki"]),
        ({"year_from": "2021", "year_to": "2021"}, ["Dune", "Loki"]),
        ({"length": "medium"}, ["Alien"]),
        ({"length": "long"}, ["Dune"]),
        ({"length": "short"}, []),
        ({"status": "running"}, ["Silo"]),
        ({"status": "ended"}, ["Loki"]),
        ({"genre": ["Science Fiction"], "watched": "no", "quality": ["1080p"]}, ["Alien", "Silo"]),
        ({"genre": ["Science Fiction"], "watched": "no", "media_type": "show"}, ["Silo"]),
    ],
)
def test_filters_narrow_each_other(query, expected):
    assert _names(**query) == expected


@pytest.mark.parametrize(("minutes", "length"), [(89, "short"), (120, "medium"), (121, "long")])
def test_the_edges_of_length(minutes, length):
    title = _title("x", runtime_minutes=minutes)
    assert LibraryQuery(length=length).apply([title]) == [title]


def test_what_does_not_apply_to_the_kind_is_dropped():
    assert _names(media_type="show", length="long") == ["Loki", "Silo"]
    assert _names(media_type="show", sort="length", reverse=True) == ["Loki", "Silo"]
    assert _names(media_type="movie", status="ended") == ["Alien", "Bare", "Dune"]


def test_the_choices_are_those_of_the_kind_shown():
    choices = choices_of(EVERYTHING, LibraryQuery(media_type=MediaType.SHOW))
    assert choices.genres == ["Action", "Adventure", "Drama", "Fantasy", "Science Fiction"]
    assert choices.people == ["Rebecca Ferguson", "Zendaya"]
    assert choices.qualities == ["1080p", "720p"]


def test_a_chip_leaves_everything_else():
    query = LibraryQuery(genre=["War", "Rock & Roll"], watched="no", sort="year", reverse=True)
    assert [c.label for c in query.chips] == ["War", "Rock & Roll", "Not watched"]
    kept = "genre=Rock+%26+Roll&watched=no"
    assert query.chips[0].without == f"/library?sort=year&reverse=true&{kept}"
    assert query.cleared == "/library?sort=year&reverse=true"
    assert LibraryQuery().url() == "/library"


@pytest.fixture
def page(logged_in, mock_client):
    mock_client.list_library = AsyncMock(return_value=LibraryTitlesResponse(titles=EVERYTHING))

    async def page(query=""):
        response = await logged_in.get(f"/library{query}")
        assert response.status_code == 200
        return response.text

    return page


async def test_the_form_as_a_browser_sends_it(page):
    text = await page(
        "?sort=title&genre=Science+Fiction&genre=Adventure&watched=&length=&status="
        "&year_from=&year_to=&person=Zendaya"
    )
    assert re.findall(r'person-name">([^<]+)<', text) == ["Dune"]
    assert "Filters (3)" in text and "1 title, " in text
    assert re.findall(r'name="genre" value="([^"]+)" checked', text) == [
        "Adventure",
        "Science Fiction",
    ]


async def test_nothing_fits_or_nothing_is_chosen(page):
    text = await page("?genre=Western")
    assert "No title fits these filters" in text and "Clear all" in text
    # A chosen genre stays visible although no title has it.
    assert 'value="Western" checked' in text
    text = await page()
    assert "Clear all" not in text and ">Filters<" in text


async def test_names_cannot_leave_the_page_script(page, mock_client):
    evil = _title("Evil", people=["</script><script>alert(1)</script>"], genres=['"><img>'])
    mock_client.list_library.return_value = LibraryTitlesResponse(titles=[evil])
    text = await page("?person=%3Cimg%3E")
    assert "<script>alert" not in text and "<img>" not in text


@pytest.mark.parametrize("query", ["?year_from=abc", "?sort=bad", "?year_to=99999"])
async def test_an_address_that_makes_no_sense_is_refused(logged_in, page, query):
    assert (await logged_in.get(f"/library{query}")).status_code == 422
