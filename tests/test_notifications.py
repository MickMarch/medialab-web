"""The Notifications page and the bell."""

import re
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    MediaType,
    Notification,
    NotificationKind,
    NotificationPart,
    NotificationsResponse,
)

from medialab_web.releases import day_text, update_time


def _update(number, text, *, days=0, kind=NotificationKind.DATE, new=False, **fields):
    return Notification(
        **{"media_type": MediaType.MOVIE, "tmdb_id": 438631, "title": "Dune", **fields},
        id=number, kind=kind, text=text, is_new=new,
        created_at=datetime.now(UTC) - timedelta(days=days),
    )  # fmt: skip


@pytest.fixture(autouse=True)
def gateway(mock_client):
    mock_client.notifications = AsyncMock(
        return_value=NotificationsResponse(
            notifications=[
                _update(4, "Dune <b> available", kind=NotificationKind.READY, new=True),
                _update(3, "Silo: season 4 starts 14 May.", new=True, poster_path="/s.jpg",
                        media_type=MediaType.SHOW, tmdb_id=125988),
                _update(2, "Stick was cancelled.", days=1, kind=NotificationKind.CANCELLED),
                _update(1, "A.Release.Name available", days=9, kind=NotificationKind.READY,
                        tmdb_id=None),
            ]
        )
    )  # fmt: skip
    mock_client.new_notifications = AsyncMock(return_value=2)
    mock_client.notifications_seen = AsyncMock()
    return mock_client


async def test_updates_by_day_with_the_new_ones_marked(logged_in):
    text = (await logged_in.get("/notifications")).text
    assert re.findall(r'notification-day">(\w+)<', text) == ["Today", "Yesterday", "Earlier"]
    assert text.count("<strong>New</strong>") == 2
    assert "/titles/movie/438631" in text and "/titles/show/125988" in text
    assert "Dune &lt;b&gt; available" in text and "/s.jpg" in text


@pytest.mark.parametrize(
    ("view", "shown"),
    [("releases", ["Silo", "Stick"]), ("ready", ["Dune", "A.Release.Name"])],
)
async def test_the_switch(logged_in, view, shown):
    text = (await logged_in.get(f"/notifications?view={view}")).text
    found = re.findall(r'notification-text">([\w.]+?)[ :]', text)
    assert found == shown


async def test_what_was_new_stays_marked_while_switching(logged_in, gateway):
    first = (await logged_in.get("/notifications")).text
    assert "view=ready&amp;seen_before=2" in first
    for update in gateway.notifications.return_value.notifications:
        update.is_new = False
    text = (await logged_in.get("/notifications?view=ready&seen_before=2")).text
    assert text.count("<strong>New</strong>") == 1


async def test_opening_the_page_marks_all_of_it_as_seen(logged_in, gateway):
    text = (await logged_in.get("/notifications?view=releases")).text
    gateway.notifications_seen.assert_not_awaited()
    assert """hx-vals='{"up_to": 4}'""" in text
    assert (await logged_in.post("/notifications/seen", data={"up_to": 4})).status_code == 204
    gateway.notifications_seen.assert_awaited_once_with(4)


async def test_an_empty_and_an_unreachable_page(logged_in, gateway):
    gateway.notifications.return_value = NotificationsResponse(notifications=[])
    text = (await logged_in.get("/notifications")).text
    assert "Nothing yet" in text and "/notifications/seen" not in text
    gateway.notifications.return_value = None
    assert "Could not load the notifications" in (await logged_in.get("/notifications")).text


@pytest.mark.parametrize(("new", "text"), [(2, ">2<"), (9, ">9<"), (10, ">9+<")])
async def test_the_bell_counts(logged_in, gateway, new, text):
    gateway.new_notifications.return_value = new
    assert text in (await logged_in.get("/partials/bell")).text


async def test_the_bell_is_empty_without_news(logged_in, gateway):
    gateway.new_notifications.return_value = 0
    assert (await logged_in.get("/partials/bell")).text.strip() == ""


@pytest.mark.parametrize("path", ["/settings/downloads", "/library", "/settings", "/search"])
async def test_the_bell_is_on_every_page_and_asks_by_itself(logged_in, gateway, path):
    gateway.list_library = AsyncMock(return_value=None)
    text = (await logged_in.get(path)).text
    assert 'hx-get="/partials/bell"' in text
    gateway.new_notifications.assert_not_awaited()


async def test_on_its_own_page_the_bell_does_not_ask(logged_in):
    assert "/partials/bell" not in (await logged_in.get("/notifications")).text


async def test_signed_out(client):
    assert (await client.get("/notifications")).status_code == 303
    assert (await client.post("/notifications/seen", data={"up_to": 1})).status_code == 303


@pytest.mark.parametrize(("new", "badge"), [(1, "1 new"), (3, "New"), (0, None)])
async def test_the_episodes_of_a_season_are_one_line(logged_in, gateway, new, badge):
    now = datetime.now(UTC)
    parts = [
        NotificationPart(id=9 - i, episode=number, created_at=now, is_new=i < new)
        for i, number in enumerate((2, 10, 1))
    ]
    season = _update(
        9, "Silo Season 4: 3 episodes are ready to watch", kind=NotificationKind.READY,
        new=new > 0, parts=parts, media_type=MediaType.SHOW, tmdb_id=125988,
    )  # fmt: skip
    gateway.notifications.return_value = NotificationsResponse(notifications=[season])
    text = (await logged_in.get("/notifications")).text
    assert text.count("notification-text") == 1
    assert re.findall(r"<li>Episode (\d+)", text) == ["1", "2", "10"]
    line = text[: text.index("<details>")]
    assert re.findall(r"<strong>(.*?)</strong>", line) == ([badge] if badge else [])
    assert text[text.index("<details>") :].count("<strong>New") == new
    assert f"seen_before={9 - new if new < len(parts) else 0}" in text


def test_an_episode_of_the_day_before_says_so():
    line = datetime.now().astimezone().replace(hour=0, minute=10)
    before = line - timedelta(minutes=20)
    assert update_time(line, line) == "00:10"
    assert update_time(before, line) == f"{day_text(before.date())}, 23:50"
