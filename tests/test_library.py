"""The Library page: the list, a title's detail, the plan and the delete."""

import re
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    LIBRARY_PLANS_MAX,
    AttentionResult,
    LibraryDeleteResult,
    LibraryDeletionPlan,
    LibraryFile,
    LibraryFilesResponse,
    LibraryPlansResponse,
    LibraryTitle,
    LibraryTitlesResponse,
    MediaType,
)

from medialab_web.schemas.errors import GatewayError

MOVIE_ID, SHOW_ID, LOST_ID = "a" * 32, "b" * 32, "c" * 32
GB = 1024**3
MOVIE = LibraryTitle(
    item_id=MOVIE_ID, media_type=MediaType.MOVIE, title="The Abyss", year=1989, tmdb_id=2756,
    path="x", size_bytes=2 * GB, resolution="1080p",
    added_at="2026-01-05T10:00:00Z", has_poster=True,
)  # fmt: skip
SHOW = LibraryTitle(
    item_id=SHOW_ID, media_type=MediaType.SHOW, title="Barry", tmdb_id=73107,
    path="x", size_bytes=9 * GB, added_at="2026-03-05T10:00:00Z", episode_count=3,
)  # fmt: skip
LOST = LibraryTitle(item_id=LOST_ID, media_type=MediaType.MOVIE, title="Hoppers", path="x")


def _file(season, episode, end=None):
    return LibraryFile(path="x", size_bytes=GB, season=season, episode=episode, episode_end=end)


@pytest.fixture(autouse=True)
def gateway(mock_client):
    mock_client.list_library = AsyncMock(
        return_value=LibraryTitlesResponse(titles=[LOST, SHOW, MOVIE])
    )
    mock_client.library_files = AsyncMock(
        return_value=LibraryFilesResponse(
            title=SHOW, files=[_file(2, 1), _file(1, 2, 3), _file(1, 1)]
        )
    )
    mock_client.library_poster = AsyncMock(return_value=(b"img", "image/webp"))
    mock_client.library_deletion_plan = AsyncMock(
        return_value=LibraryDeletionPlan(
            item_id=SHOW_ID, title="Barry", media_type=MediaType.SHOW, files=["Barry/<b>.mkv"],
            size_bytes=GB, fingerprint="f1", following=True,
        )
    )  # fmt: skip
    mock_client.delete_from_library = AsyncMock(
        return_value=LibraryDeleteResult(title="Barry", files_removed=1, bytes_freed=GB)
    )
    return mock_client


async def _names(client, query=""):
    return re.findall(r'person-name">([^<]+)<', (await client.get("/library" + query)).text)


@pytest.mark.parametrize(
    "query, expected",
    [
        ("", ["The Abyss", "Barry", "Hoppers"]),
        ("?sort=newest", ["Barry", "The Abyss", "Hoppers"]),
        ("?sort=largest", ["Barry", "The Abyss", "Hoppers"]),
        ("?media_type=movie", ["The Abyss", "Hoppers"]),
        ("?media_type=show", ["Barry"]),
        ("?reverse=true", ["Hoppers", "Barry", "The Abyss"]),
    ],
)
async def test_the_list_is_filtered_and_sorted(logged_in, query, expected):
    assert await _names(logged_in, query) == expected


async def test_a_row_shows_what_is_known(logged_in):
    page = (await logged_in.get("/library")).text
    assert "1080p \u00b7 2.00 GB \u00b7 added 2026-01-05" in page
    assert "3 titles, 11.00 GB" in page and "3 episodes" in page
    assert page.count("/poster") == 1


async def test_an_unreachable_library_says_so(logged_in, gateway):
    gateway.list_library.return_value = None
    assert "Could not load the library" in (await logged_in.get("/library")).text


async def test_the_poster_is_passed_on_and_kept_by_the_browser(logged_in, gateway):
    response = await logged_in.get(f"/library/{MOVIE_ID}/poster")
    assert (response.content, response.headers["cache-control"]) == (
        b"img",
        "private, max-age=86400",
    )
    for kind in ("text/html", "image/svg+xml"):
        gateway.library_poster.return_value = (b"<script>", kind)
        assert (await logged_in.get(f"/library/{MOVIE_ID}/poster")).status_code == 404


async def test_a_show_lists_its_seasons_and_episodes(logged_in):
    text = (await logged_in.get(f"/partials/library/{SHOW_ID}")).text
    assert re.findall(r"S\d\dE\d\d(?:-E\d\d)? <", text) == ["S01E01 <", "S01E02-E03 <", "S02E01 <"]
    assert "/titles/show/73107" in text and "/shows/73107" in text
    assert "Delete show" in text and '"season": 1' in text


async def test_a_movie_with_two_versions_deletes_one_of_them(logged_in, gateway):
    small = LibraryFile(
        path="F:\\Movies\\Abyss\\Abyss - 1080p.mkv", size_bytes=GB, resolution="1080p"
    )
    large = small.model_copy(update={"path": "Abyss - 2160p.mkv", "resolution": "4K"})
    both = MOVIE.model_copy(update={"paths": [small.path, large.path]})
    gateway.list_library.return_value = LibraryTitlesResponse(titles=[both])
    gateway.library_files.return_value = LibraryFilesResponse(title=both, files=[large, small])
    assert "2 versions" in (await logged_in.get("/library")).text
    text = (await logged_in.get(f"/partials/library/{MOVIE_ID}")).text
    assert "Delete all versions" in text and text.count(">Delete<") == 2
    assert 'aria-label="Delete Abyss - 1080p.mkv"' in text

    gateway.library_deletion_plan.return_value = LibraryDeletionPlan(
        item_id=MOVIE_ID, title="The Abyss", media_type=MediaType.MOVIE, path=small.path
    )
    plan = await logged_in.post("/library/plan", data={"item_id": MOVIE_ID, "path": small.path})
    assert (
        "Delete Abyss - 1080p.mkv?" in plan.text
        and f'name="path" value="{small.path}"' in plan.text
    )

    gateway.library_files.return_value = LibraryFilesResponse(title=MOVIE, files=[large])
    form = {"item_id": MOVIE_ID, "path": small.path, "fingerprint": "f"}
    left = (await logged_in.post("/library/delete", data=form)).text
    assert gateway.delete_from_library.await_args.args[0].path == small.path
    assert 'open hx-swap-oob="true"' in left and "Delete movie" in left


async def test_a_title_jellyfin_has_not_matched_can_only_be_deleted(logged_in, gateway):
    gateway.library_files.return_value = LibraryFilesResponse(title=LOST, files=[_file(None, None)])
    text = (await logged_in.get(f"/partials/library/{LOST_ID}")).text
    assert "Identify in Jellyfin" in text and "Delete movie" in text and "Open page" not in text


async def test_the_plan_lists_the_files_and_asks(logged_in, gateway):
    response = await logged_in.post("/library/plan", data={"item_id": SHOW_ID})
    assert response.headers["hx-retarget"] == "#dialog-slot"
    assert "Delete Barry?" in response.text and "cannot be undone" in response.text
    assert "&lt;b&gt;" in response.text and "<b>" not in response.text
    assert "stop adding new episodes" in response.text
    gateway.delete_from_library.assert_not_awaited()


async def test_a_refused_plan_offers_no_delete(logged_in, gateway):
    gateway.library_deletion_plan.return_value.refused = "not in the media folder"
    text = (await logged_in.post("/library/plan", data={"item_id": SHOW_ID})).text
    assert "not in the media folder" in text and "/library/delete" not in text


async def test_deleting_an_episode_refreshes_the_title(logged_in, gateway):
    form = {"item_id": SHOW_ID, "season": "1", "episode": "2", "fingerprint": "f1"}
    gateway.library_files.return_value = LibraryFilesResponse(
        title=SHOW.model_copy(update={"episode_count": 1}), files=[_file(1, 1), _file(2, 1)]
    )
    text = (await logged_in.post("/library/delete", data=form)).text
    assert "Deleted Barry S01E02" in text and "1.00 GB freed" in text
    row = text[text.index(f'id="library-{SHOW_ID}"') :]
    assert 'open hx-swap-oob="true"' in row and "1 episode<" in row
    assert "S01E01" in row and "S01E02" not in row
    assert f'id="library-{SHOW_ID}-S01" open' in row and f'id="library-{SHOW_ID}-S02">' in row
    sent = gateway.delete_from_library.await_args.args[0]
    assert (sent.season, sent.episode, sent.fingerprint, sent.stop_following) == (1, 2, "f1", False)


async def test_deleting_the_title_or_its_last_episode_removes_the_row(logged_in, gateway):
    removed = f'<div id="library-{SHOW_ID}" hx-swap-oob="delete">'
    form = {"item_id": SHOW_ID, "fingerprint": "f1"}
    assert removed in (await logged_in.post("/library/delete", data=form)).text
    gateway.library_files.return_value = LibraryFilesResponse(title=SHOW, files=[])
    form |= {"season": "1", "episode": "1"}
    assert removed in (await logged_in.post("/library/delete", data=form)).text


async def test_a_row_stays_when_what_is_left_is_unknown(logged_in, gateway):
    gateway.library_files.return_value = None
    form = {"item_id": SHOW_ID, "season": "1", "fingerprint": "f1"}
    text = (await logged_in.post("/library/delete", data=form)).text
    assert "Deleted Barry S01" in text and "hx-swap-oob" not in text


async def test_a_title_that_does_not_load_can_be_tried_again(logged_in, gateway):
    gateway.library_files.return_value = None
    text = (await logged_in.get(f"/partials/library/{SHOW_ID}")).text
    assert "Could not load" in text and f'hx-get="/partials/library/{SHOW_ID}"' in text


async def test_a_refusal_or_no_answer_removes_nothing(logged_in, gateway):
    form = {"item_id": SHOW_ID, "fingerprint": "f1", "stop_following": "true"}
    gateway.delete_from_library.return_value = GatewayError(
        status_code=409, code="INVALID_INPUT", detail="The files changed"
    )
    refused = (await logged_in.post("/library/delete", data=form)).text
    assert "The files changed" in refused and "hx-swap-oob" not in refused
    gateway.delete_from_library.return_value = None
    assert "did not answer" in (await logged_in.post("/library/delete", data=form)).text


# --- several titles ---


def _plan(item_id, title, **fields):
    return LibraryDeletionPlan(
        item_id=item_id, title=title, media_type=MediaType.MOVIE, size_bytes=GB,
        files=[f"{title}/{title}.mkv"], **{"fingerprint": f"f-{title}", **fields},
    )  # fmt: skip


async def test_several_titles_are_shown_before_anything_goes(logged_in, gateway):
    gateway.library_deletion_plans = AsyncMock(
        return_value=LibraryPlansResponse(
            plans=[
                _plan(MOVIE_ID, 'The "Abyss" <b>'),
                _plan(SHOW_ID, "Barry", following=True),
                _plan(LOST_ID, "Hoppers", refused="not in the media folder", fingerprint=""),
            ]
        )
    )
    ids = [MOVIE_ID, SHOW_ID, LOST_ID, "d" * 32]
    text = (await logged_in.post("/library/plans", data={"item_id": ids})).text
    assert gateway.library_deletion_plans.await_args.args[0].item_ids == ids
    assert "Delete 2 titles?" in text and "2.00 GB in total" in text and "cannot be undone" in text
    assert re.findall(r'data-item-id="(\w+)"', text) == [MOVIE_ID, SHOW_ID]
    assert "Hoppers: not in the media folder" in text and "1 of them is no longer" in text
    assert "<b>" not in text and text.count('data-following="true"') == 1
    assert "Also stop adding new episodes" in text
    # Enter in the checkbox presses the submit button, so Delete is none.
    assert '<button type="button" class="danger"' in text
    gateway.delete_from_library.assert_not_awaited()


async def test_when_every_title_is_refused_there_is_no_delete(logged_in, gateway):
    gateway.library_deletion_plans = AsyncMock(
        return_value=LibraryPlansResponse(plans=[_plan(LOST_ID, "Hoppers", refused="shared")])
    )
    text = (await logged_in.post("/library/plans", data={"item_id": [LOST_ID]})).text
    assert "Nothing to delete" in text and 'class="danger"' not in text
    assert "stop adding" not in text


async def test_plans_without_an_answer_or_for_too_many_titles(logged_in, gateway):
    gateway.library_deletion_plans = AsyncMock(return_value=None)
    answer = await logged_in.post("/library/plans", data={"item_id": [LOST_ID]})
    assert "Nothing was deleted" in answer.text
    many = [f"{n:032x}" for n in range(LIBRARY_PLANS_MAX + 1)]
    for ids in ([], ["../x"], many):
        assert (await logged_in.post("/library/plans", data={"item_id": ids})).status_code == 422


@pytest.mark.parametrize(
    ("result", "status", "body"),
    [
        (LibraryDeleteResult(title="B", files_removed=1, bytes_freed=GB), 200, {"bytes_freed": GB}),
        (
            GatewayError(status_code=409, code="X", detail="It changed"),
            409,
            {"error": "It changed"},
        ),
        (None, 502, {}),
    ],
)
async def test_a_delete_of_several_is_answered_for_the_page(
    logged_in, gateway, result, status, body
):
    gateway.delete_from_library.return_value = result
    form = {"item_id": SHOW_ID, "fingerprint": "f1", "stop_following": "true"}
    answer = await logged_in.post(
        "/library/delete", data=form, headers={"Accept": "application/json"}
    )
    assert (answer.status_code, answer.json()) == (status, body)
    assert gateway.delete_from_library.await_args.args[0].stop_following


async def test_every_row_can_be_ticked(logged_in):
    page = (await logged_in.get("/library")).text
    assert re.findall(r'library-tick" name="item_id" value="(\w)', page) == ["a", "b", "c"]
    assert f'data-most="{LIBRARY_PLANS_MAX}"' in page


async def test_signed_out_sees_nothing(client):
    assert (await client.post("/library/plans", data={})).status_code == 303
    assert (await client.get("/library")).status_code == 303
    assert (await client.post("/library/delete", data={})).status_code == 303


async def test_whoever_may_not_delete_tells_the_admins(general, gateway):
    text = (await general.get(f"/partials/library/{SHOW_ID}")).text
    path = f"/partials/library/{SHOW_ID}/done-with"
    assert f'hx-post="{path}"' in text and "danger-outline" not in text
    gateway.done_with = AsyncMock(return_value=AttentionResult(text="Sam decides."))
    assert "Sam decides." in (await general.post(path)).text
    gateway.done_with = AsyncMock(return_value=None)
    assert "Please try again." in (await general.post(path)).text


async def test_an_admin_deletes_instead(logged_in, gateway):
    assert "done-with" not in (await logged_in.get(f"/partials/library/{SHOW_ID}")).text


async def test_an_old_list_says_from_when_it_is(logged_in, gateway):
    text = (await logged_in.get("/library")).text
    assert "does not answer" not in text
    gateway.list_library.return_value = LibraryTitlesResponse(
        titles=[MOVIE], outdated_since="2026-03-05T10:07:00Z"
    )
    text = (await logged_in.get("/library")).text
    assert "Jellyfin does not answer right now. This list is from" in text
    here = datetime(2026, 3, 5, 10, 7, tzinfo=UTC).astimezone()
    assert f"{here:%Y-%m-%d %H:%M}" in text and "The Abyss" in text
