"""Which buttons a movie gets, by whether it is in cinemas or out at home, and
how release dates read. See the table in ``docs/specs/following.md``."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from urllib.parse import quote_plus

from medialab_contracts import (
    AttentionItem,
    FollowedTitle,
    MediaType,
    MovieInCinemas,
    MovieReleaseState,
    ReleaseKind,
    UndatedTitle,
    UpcomingRelease,
)

from medialab_web.constants import (
    RELEASE_KIND_TEXT,
    SHOWTIMES_QUERY,
    SHOWTIMES_URL,
    UPCOMING_LATER_LABEL,
    UPCOMING_SOON_DAYS,
    UPCOMING_SOON_LABEL,
)
from medialab_web.format import origin_text


@dataclass(frozen=True)
class MovieButtons:
    """What a movie outside the library offers."""

    one_tap: bool = True
    choose: bool = True
    follow: bool = True
    showtimes: bool = False
    dates: str = ""


ALL_BUTTONS = MovieButtons()
"""For dates that could not be read."""


def local_today() -> date:
    """The day at home (``TZ``)."""
    return datetime.now().astimezone().date()


def day_text(day: date) -> str:
    """``28 December``, with the year when it is another one."""
    text = f"{day.day} {day:%B}"
    return text if day.year == local_today().year else f"{text} {day.year}"


def home_text(day: date) -> str:
    return f"{RELEASE_KIND_TEXT[ReleaseKind.HOME]} {day_text(day)}."


def _dates_ahead(release: MovieReleaseState) -> str:
    days = ((ReleaseKind.CINEMA, release.cinema_date), (ReleaseKind.HOME, release.home_date))
    today = local_today()
    return " ".join(
        f"{RELEASE_KIND_TEXT[kind]} {day_text(day)}." for kind, day in days if day and day > today
    )


def movie_buttons(release: MovieReleaseState | None, year: str | None = None) -> MovieButtons:
    if release is None:
        return ALL_BUTTONS
    if release.out_at_home:
        return MovieButtons(follow=False)
    if release.in_cinemas:
        return MovieButtons(one_tap=False, showtimes=True, dates=_dates_ahead(release))
    is_undated = release.cinema_date is None and release.home_date is None
    if is_undated and year and year < str(local_today().year):
        # An old film that TMDB has no dates for is not one to wait for.
        return ALL_BUTTONS
    return MovieButtons(one_tap=False, choose=False, dates=_dates_ahead(release))


def showtimes_url(title: str) -> str:
    return SHOWTIMES_URL.format(query=quote_plus(SHOWTIMES_QUERY.format(title=title)))


def listed_name(title: FollowedTitle | AttentionItem) -> str:
    """``The Office (UK, 2001)`` when another show has the name, else the title."""
    origin = origin_text(title)
    return f"{title.title} ({origin})" if origin else title.title


def release_name(release: UpcomingRelease) -> str:
    """The title, with the season and episode that come out."""
    name = listed_name(release)
    if release.season is None:
        return name
    episode = "" if release.episode is None else f" episode {release.episode}"
    return f"{name}, season {release.season}{episode}"


def release_day(release: UpcomingRelease) -> str:
    """``Out at home, 28 December``, ``Starts 21 February`` or only the day."""
    text, day = RELEASE_KIND_TEXT[release.kind], day_text(release.day)
    if release.kind is ReleaseKind.SEASON_START:
        return f"{text} {day}"
    return f"{text}, {day}" if text else day


def home_day(movie: MovieInCinemas) -> str:
    if movie.home_date is None:
        return "No home release date yet"
    return f"{RELEASE_KIND_TEXT[ReleaseKind.HOME]}, {day_text(movie.home_date)}"


def awaited(title: UndatedTitle) -> str:
    """What a title without a date waits for."""
    if not title.is_read:
        return "Dates not read yet"
    if title.media_type is MediaType.MOVIE:
        return "No release date announced"
    if title.awaited_season is not None:
        season = f"eason {title.awaited_season}"
        return f"More of s{season} to come" if title.is_rest_of_season else f"S{season} announced"
    if title.last_episode_on is None:
        return "No season announced"
    return f"No new season announced. Last episode {day_text(title.last_episode_on)}"


def by_nearness(releases: Sequence[UpcomingRelease]) -> list[tuple[str, list[UpcomingRelease]]]:
    """The dates in the next days, then the later ones; only what there is."""
    last_soon = local_today() + timedelta(days=UPCOMING_SOON_DAYS)
    groups = (
        (UPCOMING_SOON_LABEL, [r for r in releases if r.day <= last_soon]),
        (UPCOMING_LATER_LABEL, [r for r in releases if r.day > last_soon]),
    )
    return [(label, rows) for label, rows in groups if rows]


def update_time(moment: datetime, under: datetime | None = None) -> str:
    """The time of an update from today or yesterday, else its day. Listed ``under``
    an update of another day it has both."""
    at_home = moment.astimezone()
    is_recent = at_home.date() >= local_today() - timedelta(days=1)
    if is_recent and under is not None and under.astimezone().date() != at_home.date():
        return f"{day_text(at_home.date())}, {at_home:%H:%M}"
    return f"{at_home:%H:%M}" if is_recent else day_text(at_home.date())
