import json
import re
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    DiscoverItem,
    DiscoverList,
    DiscoverResponse,
    FollowLevel,
    FollowStart,
    FollowStartMode,
    FollowState,
    Genre,
    GenresResponse,
    MediaType,
    MovieFollowState,
    PosterSize,
    WatchlistItem,
    WatchlistKind,
    WatchlistResponse,
    poster_url,
)

from medialab_web.constants import (
    ADD_LABEL,
    FOLLOW_BADGE_LABELS,
    KEEP_ADDING_LABEL,
    MEDIA_KIND_LABELS,
    REMOVE_LABEL,
    TMDB_ATTRIBUTION,
)

NOW = datetime(2026, 9, 27, tzinfo=UTC)
DUNE_POSTER = "/dune.jpg"


def _item(**kw) -> DiscoverItem:
    base = {
        "tmdb_id": 438631,
        "media_type": MediaType.MOVIE,
        "title": "Dune",
        "year": "2021",
        "overview": "Desert planet.",
        "vote_average": 7.9,
        "poster_path": DUNE_POSTER,
    }
    return DiscoverItem(**{**base, **kw})


def _page(*items: DiscoverItem, page: int = 1, total_pages: int = 1) -> DiscoverResponse:
    return DiscoverResponse(items=list(items), page=page, total_pages=total_pages, cached_at=NOW)


def _saved(**kw) -> WatchlistItem:
    base = {
        "tmdb_id": 1396,
        "media_type": MediaType.SHOW,
        "title": "Breaking Bad",
        "year": "2008",
        "poster_path": "/bb.jpg",
        "overview": "Chemistry.",
        "added_at": NOW,
    }
    return WatchlistItem(**{**base, **kw})


def _vals(html: str, marker: str) -> dict:
    """The hx-vals JSON of the element whose tag contains ``marker``."""
    start = html.index(marker)
    tag = html[html.rfind("<", 0, start) : html.index(">", start)]
    raw = tag.split("hx-vals='", 1)[1].split("'", 1)[0]
    return json.loads(raw)


@pytest.fixture
def discover_client(mock_client):
    mock_client.discover = AsyncMock(
        return_value=_page(
            _item(),
            _item(tmdb_id=2, title="Posterless", poster_path=None),
            page=1,
            total_pages=3,
        )
    )
    mock_client.discover_genres = AsyncMock(
        return_value=GenresResponse(
            genres=[Genre(id=28, name="Action"), Genre(id=35, name="Comedy")]
        )
    )
    return mock_client


# --- discover page ---


async def test_discover_renders_rows_with_their_kind(logged_in, discover_client):
    text = (await logged_in.get("/discover")).text
    assert f'src="{poster_url(DUNE_POSTER, PosterSize.GRID)}"' in text
    assert text.count(f'class="media-kind">{MEDIA_KIND_LABELS[MediaType.MOVIE]}<') == 2
    assert "Posterless" in text
    assert text.count('loading="lazy"') == 1
    assert text.count('hx-target="closest .title-row" hx-swap="afterend"') == 2
    discover_client.discover.assert_awaited_once_with(MediaType.MOVIE, page=1)


async def test_discover_badge_only_when_in_library(logged_in, discover_client):
    discover_client.discover = AsyncMock(return_value=_page(_item()))
    assert "Ready to watch" not in (await logged_in.get("/discover")).text
    discover_client.discover = AsyncMock(return_value=_page(_item(in_library=True)))
    assert "Ready to watch" in (await logged_in.get("/discover")).text


async def test_discover_badge_of_a_listed_title(logged_in, discover_client):
    discover_client.discover = AsyncMock(return_value=_page(_item()))
    text = (await logged_in.get("/discover")).text
    assert 'class="badge' not in text
    discover_client.discover = AsyncMock(
        return_value=_page(
            _item(
                on_watchlist=True,
                watchlist_kind=WatchlistKind.FOLLOWING,
                follow_level=FollowLevel.UPDATES,
            )
        )
    )
    text = (await logged_in.get("/discover")).text
    assert 'class="badge following"' in text and FOLLOW_BADGE_LABELS[FollowLevel.UPDATES] in text
    discover_client.discover = AsyncMock(
        return_value=_page(
            _item(
                media_type=MediaType.SHOW,
                on_watchlist=True,
                watchlist_kind=WatchlistKind.FOLLOWING,
            )
        )
    )
    text = (await logged_in.get("/discover")).text
    assert FOLLOW_BADGE_LABELS[FollowLevel.DOWNLOAD] in text


async def test_discover_genre_select_lists_genres(logged_in, discover_client):
    text = (await logged_in.get("/discover", params={"media_type": "show"})).text
    assert '<option value="28"' in text and "Action" in text
    assert '<option value="35"' in text and "Comedy" in text
    discover_client.discover_genres.assert_awaited_once_with(MediaType.SHOW)


CHRISTMAS_LISTS = [DiscoverList.TRENDING, DiscoverList.CHRISTMAS, DiscoverList.KIDS]


def _offering(*genres: Genre) -> AsyncMock:
    return AsyncMock(return_value=GenresResponse(genres=list(genres), lists=CHRISTMAS_LISTS))


async def test_lists_stand_above_the_genres(logged_in, discover_client):
    discover_client.discover_genres = _offering(Genre(id=28, name="Action"))
    text = (await logged_in.get("/discover")).text
    select = re.search(r'<select name="genre".*?</select>', text, re.S).group()
    entries = re.findall(r'<option value="(\w+)"|(<hr>)', select)
    assert [a or b for a, b in entries] == ["trending", "christmas", "kids", "<hr>", "28"]


async def test_a_genre_named_like_a_list_is_not_there_twice(logged_in, discover_client):
    discover_client.discover_genres = _offering(Genre(id=10762, name="Kids"))
    text = (await logged_in.get("/discover", params={"media_type": "show"})).text
    assert text.count(">Kids</option>") == 1


async def test_a_list_in_the_address_is_chosen(logged_in, discover_client):
    discover_client.discover_genres = _offering()
    text = (await logged_in.get("/discover", params={"genre": "christmas"})).text
    assert '<option value="christmas" selected>' in text
    discover_client.discover.assert_awaited_once_with(
        MediaType.MOVIE, page=1, listing=DiscoverList.CHRISTMAS
    )
    assert _vals(text, 'class="more"')["genre"] == "christmas"


async def test_a_list_out_of_season_opens_trending(logged_in, discover_client):
    discover_client.discover_genres = _offering()
    text = (await logged_in.get("/discover", params={"genre": "halloween"})).text
    assert '<option value="trending" selected>' in text
    discover_client.discover.assert_awaited_once_with(MediaType.MOVIE, page=1)


async def test_the_kids_genre_of_shows_is_the_kids_list(logged_in, discover_client):
    discover_client.discover_genres = _offering(Genre(id=10762, name="Kids"))
    params = {"media_type": "show", "genre": 10762}
    assert (
        '<option value="kids" selected>' in (await logged_in.get("/discover", params=params)).text
    )


async def test_a_list_is_kept_between_movies_and_shows(logged_in, discover_client):
    discover_client.discover_genres = _offering()
    text = (await logged_in.get("/discover", params={"genre": "kids"})).text
    assert "/discover?media_type=show&amp;genre=kids" in text
    assert "genre=" not in (await logged_in.get("/discover")).text


async def test_a_list_answers_when_the_genres_do_not(logged_in, discover_client):
    discover_client.discover_genres = AsyncMock(return_value=None)
    text = (await logged_in.get("/discover", params={"genre": "kids"})).text
    assert '<option value="kids" selected>' in text


async def test_a_gateway_without_lists_offers_trending(logged_in, discover_client):
    text = (await logged_in.get("/discover")).text
    assert re.findall(r'<option value="([a-z]+)"', text) == ["trending"]


async def test_more_of_a_list(logged_in, discover_client):
    params = {"media_type": "movie", "genre": "kids", "page": 2}
    await logged_in.get("/partials/discover", params=params)
    discover_client.discover.assert_awaited_once_with(
        MediaType.MOVIE, page=2, listing=DiscoverList.KIDS
    )


async def test_an_empty_choice_is_trending(logged_in, discover_client):
    await logged_in.get("/partials/discover", params={"media_type": "movie", "genre": ""})
    discover_client.discover.assert_awaited_once_with(MediaType.MOVIE, page=1)


async def test_discover_more_link_only_before_last_page(logged_in, discover_client):
    text = (await logged_in.get("/discover")).text
    assert "More" in text and '"page": 2' in text
    discover_client.discover = AsyncMock(return_value=_page(_item(), page=3, total_pages=3))
    text = (
        await logged_in.get(
            "/partials/discover", params={"media_type": "movie", "genre": "28", "page": 3}
        )
    ).text
    assert "Dune" in text and "More" not in text
    discover_client.discover.assert_awaited_once_with(MediaType.MOVIE, page=3, genre=28)


async def test_discover_tmdb_unavailable_shows_friendly_message(logged_in, discover_client):
    discover_client.discover = AsyncMock(return_value=None)
    discover_client.discover_genres = AsyncMock(return_value=None)
    response = await logged_in.get("/discover")
    assert response.status_code == 200
    assert "TMDB is not reachable" in response.text


async def test_discover_footer_has_tmdb_attribution(logged_in, discover_client):
    assert TMDB_ATTRIBUTION in (await logged_in.get("/discover")).text


async def test_nav_has_discover_and_watchlist_on_every_page(logged_in, discover_client):
    discover_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[]))
    for path in ("/settings/downloads", "/search", "/settings", "/discover", "/coming-up"):
        text = (await logged_in.get(path)).text
        assert 'href="/discover"' in text, path
        assert 'href="/coming-up"' in text and ">Coming Up<" in text, path
        assert "wishlist" not in text.lower(), path


# --- detail card and actions ---


def _detail_params(**kw) -> dict:
    return {**_item(**kw).model_dump(mode="json"), **kw}


async def test_detail_movie_download_targets_torrents(logged_in):
    text = (await logged_in.get("/partials/discover/detail", params=_detail_params())).text
    assert "Desert planet." in text and "7.9" in text
    assert 'hx-get="/partials/search/torrents"' in text
    vals = _vals(text, 'hx-get="/partials/search/torrents"')
    assert vals["tmdb_id"] == 438631 and vals["media_type"] == "movie"
    assert "/partials/search/scope" not in text


async def test_detail_show_download_targets_scope(logged_in):
    params = _detail_params(media_type="show", tmdb_id=1396, title="Breaking Bad")
    text = (await logged_in.get("/partials/discover/detail", params=params)).text
    assert 'hx-get="/partials/search/scope"' in text
    assert _vals(text, 'hx-get="/partials/search/scope"')["tmdb_id"] == 1396
    assert "/partials/search/torrents" not in text


async def test_detail_offers_to_add_or_to_stop(logged_in, discover_client):
    for media_type, stop in (("movie", REMOVE_LABEL), ("show", KEEP_ADDING_LABEL)):
        params = _detail_params(media_type=media_type)
        discover_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[]))
        text = (await logged_in.get("/partials/discover/detail", params=params)).text
        assert text.count(f">{ADD_LABEL}<") == 1 and stop not in text
        params |= {"on_watchlist": True, "watchlist_kind": "following"}
        options = {
            "movie": {"movie": MovieFollowState(followed_at=NOW)},
            "show": {
                "follow": FollowState(
                    start=FollowStart(mode=FollowStartMode.NEW_ONLY), followed_at=NOW
                )
            },
        }[media_type]
        listed = _saved(
            tmdb_id=params["tmdb_id"], media_type=media_type, kind="following", **options
        )
        discover_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[listed]))
        text = (await logged_in.get("/partials/discover/detail", params=params)).text
        assert f">{ADD_LABEL}<" not in text and stop in text


async def test_a_show_that_shares_its_name_has_its_country(logged_in, mock_client):
    office = _item(media_type=MediaType.SHOW, title="The Office", year="2001", country="UK")
    mock_client.discover = AsyncMock(return_value=_page(office))
    listed = (await logged_in.get("/partials/discover", params={"media_type": "show"})).text
    assert "· UK · 2001" in listed
    sent = {k: "" if v is None else v for k, v in office.model_dump(mode="json").items()}
    card = (await logged_in.get("/partials/discover/detail", params=sent)).text
    assert "(UK, 2001)" in card
