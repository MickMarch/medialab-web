"""Coming Up: a card per title, what needs attention, and the old addresses."""

import re
from datetime import date
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    AttentionCause,
    AttentionItem,
    AttentionKind,
    ComingUpCard,
    ComingUpPart,
    ComingUpResponse,
    FollowedTitle,
    FollowLevel,
    JobProgress,
    MediaType,
    PartState,
    ReleaseKind,
    UpcomingRelease,
    UpcomingResponse,
)

from medialab_web.coming_up import card_text, next_text, page_context, problem_text, problem_url
from medialab_web.constants import (
    JOBS_ACTIVE_REFRESH_SECONDS,
    JOBS_REFRESH_SECONDS,
    LOOKING_LABEL,
    START_ALL_LABEL,
)

PAGE = "/coming-up"
PARTIAL = "/partials/coming-up"
STICK = {"media_type": MediaType.SHOW, "tmdb_id": 7, "title": "Stick"}
DUNE = {"media_type": MediaType.MOVIE, "tmdb_id": 1, "title": "Dune"}
HALF = JobProgress(progress=0.42, download_speed=5, eta_seconds=600, state="downloading")


def _part(state: PartState, episode: int | None = None, season: int | None = 2, **kw):
    return ComingUpPart(job_id=f"j{episode}", season=season, episode=episode, state=state, **kw)


def _page(**kw) -> ComingUpResponse:
    return ComingUpResponse(**({"not_out": UpcomingResponse(releases=[], undated=[])} | kw))


def _show(*parts: ComingUpPart, **kw) -> ComingUpCard:
    return ComingUpCard(**STICK, level=FollowLevel.DOWNLOAD, parts=list(parts), **kw)


BUSY_SHOW = _show(
    _part(PartState.READY, season=1),
    _part(PartState.DOWNLOADING, 1, progress=HALF),
    _part(PartState.DOWNLOADING, 2),
    _part(PartState.FINISHING, 3),
    _part(PartState.WAITING, 4),
    looking_for=1,
)
STUCK = AttentionItem(
    kind=AttentionKind.STUCK_DOWNLOAD,
    **STICK,
    season=2,
    episode=5,
    job_id="bad1",
    cause=AttentionCause.TORRENT_GONE,
)
NOT_FOUND = AttentionItem(kind=AttentionKind.SEASON_NOT_FOUND, **STICK, season=3)
STOPPED = AttentionItem(kind=AttentionKind.MOVIE_STOPPED, **DUNE)


async def _text(logged_in, mock_client, page: ComingUpResponse | None, path: str = PAGE) -> str:
    mock_client.coming_up = AsyncMock(return_value=page)
    return (await logged_in.get(path)).text


@pytest.mark.parametrize("old", ["/jobs", "/following", "/watchlist", "/wishlist"])
async def test_old_addresses_lead_to_the_page(logged_in, old):
    response = await logged_in.get(old)
    assert (response.status_code, response.headers["location"]) == (308, PAGE)


async def test_the_page_needs_a_login(client):
    for path in (PAGE, PARTIAL, "/jobs"):
        assert (await client.get(path)).status_code == 303


async def test_a_show_is_one_card_that_opens_to_its_parts(logged_in, mock_client):
    text = await _text(logged_in, mock_client, _page(downloading=[BUSY_SHOW]))
    assert text.count("Stick</a>") == 1
    assert "2 downloading, 1 almost ready, 1 waiting, 1 ready, looking for 1 more" in text
    card = text.split('<details class="coming-card" id="coming-show-7">')[1].split("</details>")[0]
    order = ["Season 1<", "Season 2, episode 1<", "42%", "Season 2, episode 3<", "Almost ready"]
    places = [card.index(part) for part in order]
    assert places == sorted(places)
    assert card.count("<progress") == 1


async def test_a_movie_shows_its_progress_on_the_card(logged_in, mock_client):
    part = _part(PartState.DOWNLOADING, season=None, progress=HALF)
    text = await _text(
        logged_in, mock_client, _page(downloading=[ComingUpCard(**DUNE, parts=[part])])
    )
    assert '<div class="coming-card" id="coming-movie-1">' in text
    assert "42%" in text and " left</span>" in text and text.count("<progress") == 1


@pytest.mark.parametrize(
    ("card", "text"),
    [
        (ComingUpCard(**DUNE, looking_for=1), LOOKING_LABEL),
        (_show(looking_for=1), "Looking for 1 episode"),
        (_show(looking_for=4), "Looking for 4 episodes"),
        (ComingUpCard(**DUNE, parts=[_part(PartState.READY)]), ""),
    ],
)
def test_what_a_card_says(card, text):
    assert card_text(card) == text


@pytest.mark.parametrize(
    ("release", "text"),
    [
        ({**STICK, "kind": ReleaseKind.SEASON_START, "season": 3}, "Season 3 starts "),
        ({**STICK, "kind": ReleaseKind.EPISODE, "season": 2, "episode": 6}, "Next episode "),
        ({**DUNE, "kind": ReleaseKind.HOME}, "Out at home "),
    ],
)
def test_a_card_names_its_next_date(release, text):
    card = _show(next_release=UpcomingRelease(**release, day=date(2030, 2, 3)))
    assert next_text(card).startswith(text)
    assert "3 February 2030" in next_text(card)


async def test_the_groups_come_in_order(logged_in, mock_client):
    out = FollowedTitle(**(DUNE | {"tmdb_id": 3, "title": "Heat"}), level=FollowLevel.UPDATES)
    dates = UpcomingResponse(
        releases=[UpcomingRelease(**DUNE, kind=ReleaseKind.HOME, day=date(2999, 1, 1))],
        undated=[],
    )
    page = _page(
        attention=[STUCK],
        downloading=[BUSY_SHOW],
        waiting=[ComingUpCard(**DUNE, looking_for=1)],
        ready=[_show(_part(PartState.READY, 1))],
        out_now=[out],
        not_out=dates,
    )
    text = await _text(logged_in, mock_client, page)
    headings = re.findall(r"<h2>([^<]+)</h2>", text)
    assert headings == [
        "Needs attention (1)",
        "Downloading",
        "Waiting",
        "Ready to watch",
        "Out at home",
        "Not out yet",
    ]


async def test_what_needs_attention_starts_closed(logged_in, mock_client):
    page = _page(attention=[STUCK, NOT_FOUND, STOPPED], downloading=[BUSY_SHOW])
    text = await _text(logged_in, mock_client, page)
    assert '<details class="card attention" id="coming-attention">' in text
    assert '<span class="muted">Stick, Dune</span>' in text
    assert "Season 2, episode 5" in text and "The download disappeared." in text
    assert "2 problems</span>" in text
    assert "attention" not in await _text(logged_in, mock_client, _page(downloading=[BUSY_SHOW]))


@pytest.mark.parametrize(
    ("problem", "url"),
    [
        (STUCK, "/settings/downloads#job-bad1"),
        (NOT_FOUND, "/shows/7"),
        (STOPPED, "/titles/movie/1"),
    ],
)
def test_a_problem_leads_to_where_it_is_solved(problem, url):
    assert problem_url(problem) == url
    assert problem_text(problem)


@pytest.mark.parametrize("path", [PAGE, PARTIAL])
async def test_the_page_draws_itself_again(logged_in, mock_client, path):
    text = await _text(logged_in, mock_client, _page(downloading=[BUSY_SHOW]), path)
    assert f'hx-get="{PARTIAL}" hx-trigger="every {JOBS_ACTIVE_REFRESH_SECONDS}s ' in text
    text = await _text(logged_in, mock_client, _page(), path)
    assert f'hx-trigger="every {JOBS_REFRESH_SECONDS}s ' in text
    assert ("<html" in text) is (path == PAGE)


async def test_nothing_and_no_answer_say_so(logged_in, mock_client):
    assert "Nothing is on its way" in await _text(logged_in, mock_client, _page())
    text = await _text(logged_in, mock_client, None)
    assert "Could not load what is coming up" in text
    assert f'hx-get="{PARTIAL}"' in text


async def test_movies_that_only_bring_news_can_all_be_added(logged_in, mock_client):
    posted = [
        FollowedTitle(**(DUNE | {"tmdb_id": n}), level=FollowLevel.UPDATES) for n in (1, 2, 2)
    ]
    show = FollowedTitle(**STICK, level=FollowLevel.UPDATES)
    page = _page(out_now=[*posted, show])
    assert page_context(page)["posted_movies"] == 2
    text = await _text(logged_in, mock_client, page)
    assert 'hx-confirm="Add 2 movies to the library?"' in text and START_ALL_LABEL in text
    assert START_ALL_LABEL not in await _text(
        logged_in, mock_client, _page(downloading=[BUSY_SHOW])
    )


async def test_a_download_of_no_known_title_has_no_link(logged_in, mock_client):
    unknown = ComingUpCard(
        media_type=MediaType.MOVIE, tmdb_id=0, title="x.y", parts=[_part(PartState.WAITING)]
    )
    text = await _text(logged_in, mock_client, _page(waiting=[unknown]))
    assert "/titles/movie/0" not in text


async def test_all_downloads_is_under_maintenance(logged_in):
    assert 'href="/settings/downloads"' in (await logged_in.get("/settings?group=maintenance")).text
    text = (await logged_in.get("/settings/downloads")).text
    assert "<h1>All downloads</h1>" in text and 'class="back"' in text


async def test_unknown_downloads_do_not_share_a_card(logged_in, mock_client):
    unknown = {"media_type": MediaType.SHOW, "tmdb_id": 0}
    cards = [
        ComingUpCard(**unknown, title=f"x.{n}", parts=[_part(PartState.DOWNLOADING, n)])
        for n in (1, 2)
    ]
    stuck = STUCK.model_copy(update={"tmdb_id": 0})
    text = await _text(logged_in, mock_client, _page(downloading=cards, attention=[stuck]))
    assert 'id="coming-j1"' in text and 'id="coming-j2"' in text
    assert "1 problem" not in text


async def test_the_focus_and_an_open_question_survive_a_redraw(logged_in, mock_client):
    text = await _text(logged_in, mock_client, _page(downloading=[BUSY_SHOW], attention=[STUCK]))
    body = text.split('id="coming-up"')[1].split("<script>")[0]
    focusable = re.findall(r"<(?:a|summary|button)\b[^>]*>", body)
    assert focusable and all(" id=" in tag for tag in focusable)
    assert "[!document.querySelector('dialog[open]')]" in body
