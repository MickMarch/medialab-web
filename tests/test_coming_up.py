"""Coming Up: a card per title, what needs attention, and the old addresses."""

import html
import json
import re
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    AddedBy,
    AttentionAction,
    AttentionCause,
    AttentionItem,
    AttentionKind,
    AttentionResult,
    CancelResult,
    ComingUpCard,
    ComingUpPart,
    ComingUpResponse,
    EndedTitle,
    FollowedTitle,
    FollowLevel,
    FoundCopy,
    GroupRun,
    JobProgress,
    MediaType,
    MissedPart,
    MissReason,
    MovieInCinemas,
    OptionsSearch,
    PartState,
    ReleaseKind,
    SearchOption,
    StuckGroup,
    StuckReason,
    TitleCounts,
    TitleEnding,
    UndatedTitle,
    UpcomingRelease,
    UpcomingResponse,
)

from medialab_web.coming_up import (
    card_text,
    choice_url,
    codes_text,
    group_title,
    has_progress,
    next_text,
    page_context,
    question,
)
from medialab_web.constants import (
    JOBS_ACTIVE_REFRESH_SECONDS,
    JOBS_REFRESH_SECONDS,
    LOOKING_LABEL,
    START_ALL_LABEL,
)
from medialab_web.releases import release_name
from medialab_web.schemas.errors import GatewayError
from tests.conftest import ALEX_ID

PAGE = "/coming-up"
PARTIAL = "/partials/coming-up"
STICK = {"media_type": MediaType.SHOW, "tmdb_id": 7, "title": "Stick"}
DUNE = {"media_type": MediaType.MOVIE, "tmdb_id": 1, "title": "Dune"}
HALF = JobProgress(progress=0.42, download_speed=5, eta_seconds=600, state="downloading")


def _part(state: PartState, episode: int | None = None, season: int | None = 2, **kw):
    return ComingUpPart(job_id=f"j{episode}", season=season, episode=episode, state=state, **kw)


def _page(**kw) -> ComingUpResponse:
    return ComingUpResponse(**({"not_out": UpcomingResponse(releases=[], undated=[])} | kw))


def _missed(reason: MissReason, episode: int | None = None) -> MissedPart:
    season = None if episode is None else 1
    now = datetime.now(UTC)
    return MissedPart(season=season, episode=episode, reason=reason, searched_at=now)


def _show(*parts: ComingUpPart, **kw) -> ComingUpCard:
    return ComingUpCard(**STICK, level=FollowLevel.DOWNLOAD, parts=list(parts), **kw)


def _stuck(*items: AttentionItem, **kw) -> dict:
    """A page's lists for stuck downloads of one title, for who can deal with them."""
    groups: dict[StuckReason, list[AttentionItem]] = {}
    for item in items:
        groups.setdefault(item.reason, []).append(item)
    first = items[0]
    card = ComingUpCard(
        media_type=first.media_type,
        tmdb_id=first.tmdb_id,
        title=first.title,
        groups=[StuckGroup(reason=reason, items=found) for reason, found in groups.items()],
        **({"counts": TitleCounts(needs_you=len(items))} | kw),
    )
    return {"attention": list(items), "needs_you": [card]}


BUSY_SHOW = _show(
    _part(PartState.READY, season=1),
    _part(PartState.DOWNLOADING, 1, progress=HALF),
    _part(PartState.DOWNLOADING, 2),
    _part(PartState.FINISHING, 3),
    _part(PartState.WAITING, 4),
    looking_for=1,
    counts=TitleCounts(asked=6, ready=1, downloading=3, starting=1, looking_for=1),
)
STUCK = AttentionItem(
    id="job-bad1",
    text="Alex is waiting for Stick S2 E5. The download is gone.",
    actions=[AttentionAction.TRY_ANOTHER, AttentionAction.CHOOSE_VERSION, AttentionAction.GIVE_UP],
    kind=AttentionKind.STUCK_DOWNLOAD,
    **STICK,
    season=2,
    episode=5,
    job_id="bad1",
    cause=AttentionCause.TORRENT_GONE,
    reason=StuckReason.GONE,
)
STOPPED = AttentionItem(
    id="movie-1", kind=AttentionKind.MOVIE_STOPPED, reason=StuckReason.MOVIE_STOPPED, **DUNE
)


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
    assert "1 of 6 ready, 3 downloading, 1 waiting to start, looking for 1" in text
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
        (_show(counts=TitleCounts(looking_for=4)), "Looking for 4"),
        (_show(counts=TitleCounts(asked=3, ready=3)), "All 3 ready"),
        (_show(counts=TitleCounts(asked=3, slow=3)), "0 of 3 ready, 3 slow"),
        (
            _show(counts=TitleCounts(needs_you=1, with_admin=2)),
            "1 needs you, 2 waiting for an admin",
        ),
        (
            _show(
                counts=TitleCounts(
                    asked=62, ready=6, downloading=2, slow=10, needs_you=15, not_found=29
                )
            ),
            "6 of 62 ready, 2 downloading, 10 slow, 15 need you, 29 not found",
        ),
        (
            ComingUpCard(**DUNE, looking_for=1, not_found=[_missed(MissReason.FEW_SHARERS)]),
            "No good copy found: too few sharers",
        ),
        (_stuck(STOPPED)["needs_you"][0], "The download stopped"),
        (_show(counts=TitleCounts(asked=0)), ""),
        (_show(counts=TitleCounts(asked=3, ready=2, gone=1)), "2 of 3 ready, 1 not in the library"),
        (
            _stuck(
                STUCK.model_copy(update={"reason": StuckReason.OVER_LIMIT}),
                counts=TitleCounts(not_found=2),
            )["needs_you"][0],
            "2 not found, over the limit",
        ),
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
        **_stuck(STUCK),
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
    page = _page(
        attention=[STUCK, STOPPED],
        needs_you=_stuck(STUCK)["needs_you"] + _stuck(STOPPED)["needs_you"],
    )
    text = await _text(logged_in, mock_client, page)
    assert '<details class="card attention" id="coming-attention">' in text
    assert '<span class="muted">Stick, Dune</span>' in text
    assert "Needs attention (2)" in text
    assert "The download is gone, 1 episode</strong>" in text
    assert 'id="coming-attention"' not in await _text(
        logged_in, mock_client, _page(downloading=[BUSY_SHOW])
    )


async def test_what_can_be_done_is_there_as_buttons(logged_in, mock_client):
    text = await _text(logged_in, mock_client, _page(**_stuck(STUCK)))
    assert f'hx-post="{PARTIAL}/attention/job-bad1/try_another"' in text
    assert 'href="/settings/downloads#job-bad1"' in text
    assert (
        "Give up on Stick, Season 2, episode 5? Only this episode is not looked for anymore."
    ) in text
    assert 'aria-label="Try another copy: Stick, Season 2, episode 5"' in text


def test_another_version_of_a_movie_is_chosen_on_its_page():
    assert choice_url(STOPPED) == "/titles/movie/1"


async def test_a_title_to_delete_shows_its_files_first(logged_in, mock_client):
    item = AttentionItem(
        id="done-x",
        kind=AttentionKind.DONE_WITH,
        **DUNE,
        item_id="a" * 32,
        actions=[AttentionAction.DELETE, AttentionAction.KEEP],
    )
    text = await _text(logged_in, mock_client, _page(attention=[item], downloading=[BUSY_SHOW]))
    assert 'hx-post="/library/plan"' in text and f'{{"item_id": "{"a" * 32}"}}' in text
    assert "attention/done-x/delete" not in text and "problem" not in text


async def test_a_press_says_what_came_of_it(general, mock_client):
    mock_client.coming_up = AsyncMock(return_value=_page())
    mock_client.deal_with = AsyncMock(return_value=AttentionResult(text="Sam is <b>on it."))
    path = f"{PARTIAL}/attention/job-bad1/ask_admin"
    text = (await general.post(path)).text
    assert (
        "Sam is &lt;b&gt;on it." in text and 'id="coming-outcome" hx-swap-oob="innerHTML"' in text
    )
    page = (await general.get("/coming-up")).text
    assert '<div id="coming-outcome" role="status"></div>' in page  # outside what is redrawn
    mock_client.deal_with.assert_awaited_once_with("job-bad1", AttentionAction.ASK_ADMIN)
    refusal = GatewayError(code="INVALID_INPUT", detail="Already taken care of.", status_code=409)
    mock_client.deal_with = AsyncMock(return_value=refusal)
    response = await general.post(path)
    assert "Already taken care of." in response.text
    assert response.headers["hx-retarget"] == "#dialog-slot"
    assert response.headers["hx-trigger"] == "coming-up-changed"
    assert "coming-up-changed from:body" in page
    mock_client.deal_with = AsyncMock(return_value=None)
    assert "did not answer" in (await general.post(path)).text


@pytest.mark.parametrize("bad", ["a.b", "a%2Fb", "a%3Fb", "x" * 101])
async def test_an_item_cannot_lead_somewhere_else(logged_in, mock_client, bad):
    mock_client.deal_with = AsyncMock()
    response = await logged_in.post(f"{PARTIAL}/attention/{bad}/keep")
    assert not response.is_success
    mock_client.deal_with.assert_not_awaited()


async def test_their_own_stuck_title_can_still_be_called_off(general, mock_client):
    text = await _text(general, mock_client, _page(**_stuck(STUCK, added_by=ALEX)))
    assert CALL_OFF in text
    not_placed = STUCK.model_copy(update={"cause": AttentionCause.RENAME})
    assert CALL_OFF not in await _text(
        general, mock_client, _page(**_stuck(not_placed, added_by=ALEX))
    )


@pytest.mark.parametrize(
    ("items", "text"), [([STUCK, STUCK], ">1<"), ([STOPPED], ""), ([], ""), (None, "")]
)
async def test_the_menu_counts_what_can_be_done(logged_in, mock_client, items, text):
    mock_client.attention = AsyncMock(return_value=items)
    count = (await logged_in.get("/partials/attention-count")).text.strip()
    assert text in count and bool(count) is bool(text)


async def test_the_menu_asks_on_every_other_page(logged_in, mock_client):
    asks = 'hx-get="/partials/attention-count"'
    assert asks in (await logged_in.get("/search")).text
    assert asks not in await _text(logged_in, mock_client, _page())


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
        ComingUpCard(
            **unknown, title=f"x.{n}", job_id=f"j{n}", parts=[_part(PartState.DOWNLOADING, n)]
        )
        for n in (1, 2)
    ]
    text = await _text(logged_in, mock_client, _page(downloading=cards))
    assert 'id="coming-j1"' in text and 'id="coming-j2"' in text


async def test_the_focus_and_an_open_question_survive_a_redraw(logged_in, mock_client):
    text = await _text(logged_in, mock_client, _page(downloading=[BUSY_SHOW], **_stuck(STUCK)))
    body = text.split('id="coming-up"')[1].split("<script>")[0]
    focusable = re.findall(r"<(?:a|summary|button)\b[^>]*>", body)
    assert focusable and all(" id=" in tag for tag in focusable)
    assert "[!document.querySelector('dialog[open], .attention-actions .htmx-request')]" in body


async def test_every_title_is_a_card_with_its_poster_and_page(logged_in, mock_client):
    """In each section, and once each."""

    def title(number: int) -> dict:
        names = {"tmdb_id": number, "title": f"T{number}", "poster_path": f"/p{number}.jpg"}
        return {"media_type": MediaType.MOVIE} | names

    day = {"kind": ReleaseKind.HOME, "day": date(2999, 1, 1)}
    page = _page(
        waiting=[ComingUpCard(**title(1), looking_for=1)],
        ready=[ComingUpCard(**title(2), parts=[_part(PartState.READY)])],
        out_now=[FollowedTitle(**title(3))],
        not_out=UpcomingResponse(
            in_cinemas=[MovieInCinemas(**title(4))],
            releases=[UpcomingRelease(**title(5), **day)],
            undated=[UndatedTitle(**title(6))],
            ended=[EndedTitle(**title(7), ending=TitleEnding.CANCELLED)],
        ),
    )
    text = await _text(logged_in, mock_client, page)
    for number in range(1, 8):
        card = text.split(f'id="coming-movie-{number}"')
        assert len(card) == 2
        card_text = card[1].split('class="coming-card"')[0]
        assert f"/p{number}.jpg" in card_text
        assert f'aria-label="Open page: T{number}"' in card_text
    assert "Showtimes: T4" in text
    body = text.split('id="coming-up"')[1].split("<script>")[0]
    assert all(" id=" in tag for tag in re.findall(r"<(?:a|summary|button)\b[^>]*>", body))


async def test_calling_off_what_is_partly_there_says_so(logged_in, mock_client):
    text = await _text(logged_in, mock_client, _page(downloading=[BUSY_SHOW]))
    assert "Stop getting the rest</button>" in text and "Don&#39;t add it" not in text
    nothing = _show(_part(PartState.DOWNLOADING, 1))
    text = await _text(logged_in, mock_client, _page(downloading=[nothing]))
    assert "Don&#39;t add it</button>" in text and "Stop getting the rest" not in text


# --- who added it, and what waits for an admin ---

ALEX = AddedBy(id=ALEX_ID, name="Alex")
SAM = AddedBy(id="b" * 32, name="Sam")
CALL_OFF = f'hx-delete="{PARTIAL}/show/7"'


async def test_a_card_says_who_added_it(general, mock_client):
    text = await _text(general, mock_client, _page(waiting=[_show(added_by=ALEX)]))
    assert "Added by you" in text and CALL_OFF in text
    text = await _text(general, mock_client, _page(waiting=[_show(added_by=SAM)]))
    assert "Added by <bdi>Sam</bdi>" in text and CALL_OFF not in text


async def test_an_admin_can_call_off_anything_that_is_not_ready(logged_in, mock_client):
    assert CALL_OFF in await _text(logged_in, mock_client, _page(waiting=[_show()]))
    assert CALL_OFF not in await _text(logged_in, mock_client, _page(ready=[_show()]))


async def test_calling_off_draws_the_page_again_or_says_why_not(general, mock_client):
    mock_client.coming_up = AsyncMock(return_value=_page())
    mock_client.cancel_title = AsyncMock(return_value=CancelResult(is_removed=True, downloads=1))
    assert "Nothing" in (await general.delete(f"{PARTIAL}/show/7")).text
    mock_client.cancel_title.assert_awaited_once_with(MediaType.SHOW, 7)
    refusal = GatewayError(code="NOT_YOURS", detail="Sam added this.", status_code=403)
    mock_client.cancel_title = AsyncMock(return_value=refusal)
    assert "Sam added this." in (await general.delete(f"{PARTIAL}/show/7")).text


@pytest.mark.parametrize(
    ("fields", "words"),
    [({"is_delayed": True}, "Delayed"), ({"waits_for_admin": True}, "Waits for an admin")],
)
async def test_what_holds_a_title_up_is_said_in_plain_words(general, mock_client, fields, words):
    text = await _text(general, mock_client, _page(waiting=[_show(added_by=ALEX, **fields)]))
    assert f'<span class="badge">{words}</span>' in text


async def test_a_new_person_is_let_in_there(logged_in, mock_client):
    waiting = AttentionItem(
        id=f"person-{ALEX_ID}",
        kind=AttentionKind.NEW_PERSON,
        title="Alex",
        text='"Alex" wants to use medialab.',
        actions=[AttentionAction.APPROVE, AttentionAction.APPROVE_ADMIN, AttentionAction.REFUSE],
        added_by=ALEX,
    )
    text = await _text(logged_in, mock_client, _page(attention=[waiting]))
    assert "wants to use medialab." in text and 'class="avatar' in text
    assert "Let Alex in as an admin?" in text and "Do not let Alex in?" in text
    assert "Let Alex in?" not in text


async def test_a_download_that_may_be_another_show(logged_in, mock_client):
    actions = [AttentionAction.RIGHT_SHOW, AttentionAction.WRONG_SHOW]
    held = STUCK.model_copy(
        update={
            "cause": AttentionCause.MAY_BE_WRONG,
            "reason": StuckReason.MAY_BE_WRONG,
            "actions": actions,
        }
    )
    text = await _text(logged_in, mock_client, _page(**_stuck(held)))
    assert "It&#39;s the right one</button>" in text and "Wrong show</button>" in text
    assert "Delete this download? It is never picked for Stick again." in text


OFFICE = {"media_type": MediaType.SHOW, "tmdb_id": 2996, "title": "The Office", "year": "2001"}


async def test_only_a_shared_name_has_its_country_and_year(logged_in, mock_client):
    titles = [UndatedTitle(**OFFICE, country="UK"), UndatedTitle(**STICK, year="2025")]
    page = _page(
        downloading=[ComingUpCard(**OFFICE, country="UK", parts=[_part(PartState.DOWNLOADING, 1)])],
        waiting=[ComingUpCard(**STICK, year="2025", looking_for=1)],
        not_out=UpcomingResponse(releases=[], undated=titles),
    )
    text = await _text(logged_in, mock_client, page)
    assert 'The Office</a> <span class="muted">(UK, 2001)</span>' in text
    assert "The Office (UK, 2001)</a>" in text
    assert "2025" not in text


@pytest.mark.parametrize(
    ("country", "name"),
    [("UK", "The Office (UK, 2001), season 2 episode 3"), (None, "The Office, season 2 episode 3")],
)
def test_the_country_stands_before_the_episode(country, name):
    release = UpcomingRelease(
        **OFFICE,
        country=country,
        kind=ReleaseKind.EPISODE,
        day=date(2030, 1, 1),
        season=2,
        episode=3,
    )
    assert release_name(release) == name


def test_problems_with_two_shows_of_one_name_are_told_apart():
    cards = [ComingUpCard(**OFFICE, country=country) for country in ("UK", "USA", "USA")]
    titles = page_context(_page(needs_you=cards))["problem_titles"]
    assert titles == ["The Office (UK, 2001)", "The Office (USA, 2001)"]


async def test_a_download_that_nobody_shares_can_be_waited_for(logged_in, mock_client):
    actions = [AttentionAction.TRY_ANOTHER, AttentionAction.KEEP_WAITING]
    item = STUCK.model_copy(update={"cause": AttentionCause.NOBODY_SHARES, "actions": actions})
    text = await _text(logged_in, mock_client, _page(**_stuck(item)))
    assert "Keep waiting</button>" in text and "/keep_waiting" in text


def _episodes(*scopes: tuple[int | None, int | None], **update) -> list[AttentionItem]:
    return [
        STUCK.model_copy(update={"id": f"job-{n}", "season": s, "episode": e} | update)
        for n, (s, e) in enumerate(scopes)
    ]


@pytest.mark.parametrize(
    ("scopes", "text"),
    [
        ([(6, n) for n in (5, 7, 8, 9, 10)], "S6 E5, E7, E8 and 2 more"),
        ([(6, 5), (7, 1)], "S6 E5, S7 E1"),
        ([(6, None), (7, None)], "Season 6, Season 7"),
        ([(None, None)], "The whole show"),
        ([(2, None), (2, None)], "Season 2"),
    ],
)
def test_episodes_are_named_in_short(scopes, text):
    assert codes_text(_episodes(*scopes)) == text


async def test_a_card_opens_to_what_is_stuck_by_reason(logged_in, mock_client):
    nobody = _episodes((6, 5), (6, 7), reason=StuckReason.NOBODY_SHARES)
    half = STUCK.model_copy(update={"reason": StuckReason.STOPPED_PARTWAY, "progress": 0.4})
    missed = [_missed(MissReason.FEW_SHARERS, n) for n in (1, 2)]
    missed.append(_missed(MissReason.NOT_LISTED, 3))
    page = _page(**_stuck(*nobody, half, not_found=missed, looking_for=3))
    text = await _text(logged_in, mock_client, page)
    order = [
        'id="coming-show-7"',
        "Nobody shares these, 2 episodes</strong>",
        "S6 E5, E7<",
        "Season 6, episode 5<",
        "Stopped partway, the last sharer left, 1 episode</strong>",
        "Season 2, episode 5, 40%",
        "No good copy found, 3 episodes</strong>",
        "2 have too few sharers",
        "S1 E1, E2<",
        "1 was not found at all",
        "Open page</a>",
    ]
    places = [text.index(part) for part in order]
    assert places == sorted(places)
    assert text.count('id="coming-show-7"') == 1


async def test_who_cannot_do_anything_is_told_who_can(general, mock_client):
    with_admin = STUCK.model_copy(update={"actions": [], "text": "Stick is stuck. Sam is on it."})
    [card] = _stuck(with_admin, counts=TitleCounts(with_admin=1))["needs_you"]
    text = await _text(general, mock_client, _page(attention=[with_admin], waiting=[card]))
    assert "1 waiting for an admin" in text and "Sam is on it." in text
    assert "attention-actions" not in text.split('id="coming-show-7"')[1]
    assert 'id="coming-attention"' not in text


async def test_slow_says_so_and_what_is_over_the_limit_says_what(logged_in, mock_client):
    slow = _show(_part(PartState.SLOW, 1, progress=HALF), counts=TitleCounts(slow=1))
    assert "42%, no data for an hour" in await _text(logged_in, mock_client, _page(waiting=[slow]))
    update = {"reason": StuckReason.OVER_LIMIT, "text": "Alex wants Stick, 120 GB."}
    text = await _text(logged_in, mock_client, _page(**_stuck(STUCK.model_copy(update=update))))
    assert "Alex wants Stick, 120 GB." in text


async def test_a_title_that_is_not_out_says_who_added_it(general, mock_client):
    dates = UpcomingResponse(releases=[], undated=[UndatedTitle(**STICK, added_by=SAM)])
    text = await _text(general, mock_client, _page(not_out=dates))
    assert "Added by <bdi>Sam</bdi>" in text


def test_a_season_and_an_episode_are_two_downloads():
    [card] = _stuck(*_episodes((1, None), (2, 3)))["needs_you"]
    assert group_title(card.groups[0]) == "The download is gone, 2 downloads"


def test_a_title_that_needs_somebody_still_shows_its_progress_soon():
    part = _part(PartState.DOWNLOADING, 1, progress=HALF)
    assert has_progress(_page(**_stuck(STUCK, parts=[part])))


def test_giving_up_says_what_ends():
    show = STUCK.model_copy(update={"season": None, "episode": None})
    for item, title in ((show, "Stick"), (STOPPED, "Dune")):
        assert question(item, AttentionAction.GIVE_UP) == (
            f"Give up on {title}? It is not looked for anymore."
        )
    season = STUCK.model_copy(update={"episode": None})
    assert "Only this season" in question(season, AttentionAction.GIVE_UP)


def _group(*actions: AttentionAction, count: int = 3, reason=StuckReason.NOBODY_SHARES, run=None):
    items = [
        STUCK.model_copy(
            update={
                "id": f"job-g{n}",
                "media_type": MediaType.SHOW,
                "tmdb_id": 7,
                "title": "Stick",
                "season": 1,
                "episode": n,
                "reason": reason,
                "actions": list(actions) if n > 1 else list(actions[:1]),
            }
        )
        for n in range(1, count + 1)
    ]
    page = _stuck(*items, run=run)
    page["needs_you"][0].groups[0].actions = list(actions)
    return _page(**page)


async def test_one_button_for_a_group(logged_in, mock_client):
    page = _group(AttentionAction.TRY_ANOTHER, AttentionAction.GIVE_UP)
    text = await _text(logged_in, mock_client, page)
    assert f'hx-post="{PARTIAL}/show/7/attention/try_another"' in text
    assert "Try another copy (all)" in text
    # The first episode cannot be given up.
    assert "Give up (2)" in text
    ids = html.unescape(text.split("attention/give_up")[1].split("hx-vals='")[1].split("'")[0])
    assert json.loads(ids) == {"item_ids": ["job-g2", "job-g3"]}
    assert "Give up on 2 downloads of Stick?" in text


async def test_what_arrived_is_not_deleted_unasked(logged_in, mock_client):
    page = _group(AttentionAction.TRY_ANOTHER, reason=StuckReason.STOPPED_PARTWAY)
    assert "What arrived of them so far" in await _text(logged_in, mock_client, page)
    page = _group(AttentionAction.TRY_ANOTHER)
    assert "What arrived of them so far" not in await _text(logged_in, mock_client, page)


async def test_the_progress_of_an_answer(logged_in, mock_client):
    run = GroupRun(action=AttentionAction.TRY_ANOTHER, total=15, done=4)
    text = await _text(logged_in, mock_client, _group(AttentionAction.TRY_ANOTHER, run=run))
    assert "Try another copy: 4 of 15 done" in text
    assert "(all)" not in text
    assert f"every {JOBS_ACTIVE_REFRESH_SECONDS}s" in text
    over = run.model_copy(update={"is_running": False, "text": "Another copy: 1 of 15. <b>"})
    text = await _text(logged_in, mock_client, _group(AttentionAction.TRY_ANOTHER, run=over))
    assert "Another copy: 1 of 15. &lt;b&gt;" in text and "(all)" in text
    assert f"every {JOBS_REFRESH_SECONDS}s" in text


async def test_answering_a_group(general, mock_client):
    mock_client.coming_up = AsyncMock(return_value=_page())
    mock_client.deal_with_several = AsyncMock(return_value=AttentionResult(text="Working on 2."))
    path = f"{PARTIAL}/show/7/attention/keep_waiting"
    answered = await general.post(path, data={"item_ids": ["job-a", "job-b"]})
    assert "Working on 2." in answered.text
    mock_client.deal_with_several.assert_awaited_once_with(
        MediaType.SHOW, 7, ["job-a", "job-b"], AttentionAction.KEEP_WAITING
    )
    assert (await general.post(path)).status_code == 422
    refusal = GatewayError(code="INVALID_INPUT", detail="Already taken care of.", status_code=409)
    mock_client.deal_with_several = AsyncMock(return_value=refusal)
    assert "Already taken care of." in (await general.post(path, data={"item_ids": "a"})).text


SEARCH = f"{PARTIAL}/show/7/search"


def _sent(text: str, after: str) -> dict:
    return json.loads(html.unescape(text.split(after)[1].split("hx-vals='")[1].split("'")[0]))


async def test_other_options_are_for_an_admin(logged_in, mock_client):
    page = _group(AttentionAction.TRY_ANOTHER, AttentionAction.GIVE_UP)
    page.needs_you[0].not_found = [_missed(MissReason.FEW_SHARERS, 4)]
    text = await _text(logged_in, mock_client, page)
    asked = _sent(text, "nobody_shares-options-1")
    assert asked == {
        "item_ids": ["job-g1", "job-g2", "job-g3"],
        "episodes": [],
        "options": ["lower_quality"],
    }
    asked = _sent(text, "missed-options-3")
    assert (asked["item_ids"], asked["episodes"]) == ([], ["1x4"])
    assert asked["options"] == ["lower_quality", "fewer_sharers"]


async def test_no_other_options_for_anyone_else(general, mock_client):
    page = _group(AttentionAction.TRY_ANOTHER)
    assert "Other options" not in await _text(general, mock_client, page)


async def test_what_was_found_is_asked_first(logged_in, mock_client):
    page = _group(AttentionAction.TRY_ANOTHER)
    search = OptionsSearch(
        id="s1",
        media_type=MediaType.SHOW,
        tmdb_id=7,
        options=[SearchOption.LOWER_QUALITY],
        total=3,
        done=1,
        text="Looking for other copies: 1 of 3",
    )
    page.needs_you[0].search = search
    text = await _text(logged_in, mock_client, page)
    assert "Looking for other copies: 1 of 3" in text and "Get these" not in text
    assert "Other options" not in text
    assert f"every {JOBS_ACTIVE_REFRESH_SECONDS}s" in text
    copies = [
        FoundCopy(season=1, episode=1, release_name="a", resolution="720p", size_bytes=10**9),
        FoundCopy(season=1, episode=2, release_name="b", size_bytes=10**9, arrived=0.4),
    ]
    over = {"is_running": False, "done": 3, "found": copies, "details": "2 GB: 2 in 720p."}
    page.needs_you[0].search = search.model_copy(update=over)
    text = await _text(logged_in, mock_client, page)
    assert "2 GB: 2 in 720p." in text and "Get these 2" in text
    assert _sent(text, "found-copies") == {"search_id": "s1"}
    page.needs_you[0].search = search.model_copy(update=over | {"found": [], "details": "None."})
    text = await _text(logged_in, mock_client, page)
    assert "None." in text and "Get " not in text.split('id="coming-show-7"')[1]


async def test_asking_for_a_search(logged_in, mock_client):
    mock_client.coming_up = AsyncMock(return_value=_page())
    done = AttentionResult(text="Looking for other copies of 2.")
    mock_client.search_with_options = AsyncMock(return_value=done)
    form = {"item_ids": ["job-a"], "episodes": ["6x11"], "options": ["fewer_sharers"]}
    assert done.text in (await logged_in.post(SEARCH, data=form)).text
    asked = mock_client.search_with_options.await_args.args[2]
    assert (asked.item_ids, asked.options) == (["job-a"], [SearchOption.FEWER_SHARERS])
    assert (asked.episodes[0].season, asked.episodes[0].episode) == (6, 11)
    for bad in ({"episodes": ["6-11"]}, {"options": []}, {"options": ["all"]}):
        assert (await logged_in.post(SEARCH, data=form | bad)).status_code == 422
    nothing = await logged_in.post(SEARCH, data={"options": ["fewer_sharers"]})
    assert "nothing to look for" in nothing.text


async def test_getting_or_forgetting_what_was_found(logged_in, mock_client):
    mock_client.coming_up = AsyncMock(return_value=_page())
    mock_client.accept_found = AsyncMock(return_value=AttentionResult(text="Getting 2."))
    mock_client.forget_search = AsyncMock(return_value=AttentionResult(text="Nothing was changed."))
    assert "Getting 2." in (await logged_in.post(f"{SEARCH}/accept", data={"search_id": "s1"})).text
    assert "Nothing was changed." in (await logged_in.delete(SEARCH)).text


async def test_what_came_of_a_title_without_a_card(logged_in, mock_client):
    page = _page()
    page.other_runs = [
        GroupRun(title="Severance", action=AttentionAction.GIVE_UP, total=2, done=1),
        GroupRun(
            title="Dune",
            action=AttentionAction.GIVE_UP,
            total=2,
            is_running=False,
            text="Given up.",
        ),
    ]
    text = await _text(logged_in, mock_client, page)
    assert "Severance: Give up: 1 of 2 done" in text and "Dune: Given up." in text
    assert f"every {JOBS_ACTIVE_REFRESH_SECONDS}s" in text
