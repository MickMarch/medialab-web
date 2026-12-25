"""Links from a title's page to IMDb and Rotten Tomatoes."""

from unittest.mock import AsyncMock

import pytest
from medialab_contracts import MediaType, TitleDetail

from medialab_web.format import review_links


def _title(**kw) -> TitleDetail:
    return TitleDetail(
        **{"media_type": MediaType.SHOW, "tmdb_id": 1, "title": "Tom & Jerry: 100%?", **kw}
    )


def test_an_id_opens_the_title_itself():
    assert (
        dict(review_links(_title(imdb_id="tt123")))["IMDb"] == "https://www.imdb.com/title/tt123/"
    )


def test_an_odd_id_stays_inside_the_address():
    assert dict(review_links(_title(imdb_id="../x?y")))["IMDb"].endswith("/title/..%2Fx%3Fy/")


def test_without_an_id_both_are_searches():
    query = "Tom+%26+Jerry%3A+100%25%3F"
    assert review_links(_title()) == [
        ("IMDb", f"https://www.imdb.com/find/?q={query}"),
        ("Rotten Tomatoes", f"https://www.rottentomatoes.com/search?search={query}"),
    ]


@pytest.mark.parametrize("media_type", MediaType)
async def test_the_page_opens_them_in_a_new_tab(logged_in, mock_client, media_type):
    mock_client.title_detail = AsyncMock(
        return_value=_title(media_type=media_type, imdb_id="tt123")
    )
    text = (await logged_in.get(f"/titles/{media_type.value}/1")).text
    new_tab = 'target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer"'
    assert f'<a href="https://www.imdb.com/title/tt123/" {new_tab}>IMDb</a>' in text
    assert f"{new_tab}>Rotten Tomatoes</a>" in text
