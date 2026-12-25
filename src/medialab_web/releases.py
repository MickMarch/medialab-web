"""Which buttons a movie gets, by whether it is in cinemas or out at home, and
how release dates read. See the table in ``docs/specs/following.md``."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from urllib.parse import quote_plus

from medialab_contracts import (
    MediaType,
    MovieFollowState,
    MovieReleaseState,
    MovieStage,
    ReleaseKind,
    UpcomingRelease,
)

from medialab_web.client import OrchestratorClient
from medialab_web.constants import (
    RELEASE_KIND_TEXT,
    SHOWTIMES_QUERY,
    SHOWTIMES_URL,
    UPCOMING_LATER_LABEL,
    UPCOMING_SOON_DAYS,
    UPCOMING_SOON_LABEL,
)
from medialab_web.schemas.discover import CardItem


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


async def buttons_for(client: OrchestratorClient, item: CardItem) -> MovieButtons:
    if item.media_type is not MediaType.MOVIE or item.in_library:
        return ALL_BUTTONS
    return movie_buttons(await client.movie_release(item.tmdb_id), item.year)


def followed_buttons(movie: MovieFollowState | None) -> MovieButtons:
    """From what the last check of a followed movie found, without a lookup."""
    if movie is None or movie.last_checked_at is None:
        return ALL_BUTTONS
    today = local_today()
    cinema, home = movie.availability.cinema_date, movie.availability.home_date
    is_due = home is not None and home > today
    if not is_due and (movie.paused or movie.stage is not MovieStage.WAITING):
        return ALL_BUTTONS
    in_cinemas = cinema is not None and cinema <= today
    return movie_buttons(
        MovieReleaseState(cinema_date=cinema, home_date=home, in_cinemas=in_cinemas)
    )


def showtimes_url(title: str) -> str:
    return SHOWTIMES_URL.format(query=quote_plus(SHOWTIMES_QUERY.format(title=title)))


def release_name(release: UpcomingRelease) -> str:
    """The title, with the season and episode that come out."""
    if release.season is None:
        return release.title
    episode = "" if release.episode is None else f" episode {release.episode}"
    return f"{release.title}, season {release.season}{episode}"


def release_day(release: UpcomingRelease) -> str:
    """``Out at home, 28 December``, ``Starts 21 February`` or only the day."""
    text, day = RELEASE_KIND_TEXT[release.kind], day_text(release.day)
    if release.kind is ReleaseKind.SEASON_START:
        return f"{text} {day}"
    return f"{text}, {day}" if text else day


def by_nearness(releases: Sequence[UpcomingRelease]) -> list[tuple[str, list[UpcomingRelease]]]:
    """The dates in the next days, then the later ones; only what there is."""
    last_soon = local_today() + timedelta(days=UPCOMING_SOON_DAYS)
    groups = (
        (UPCOMING_SOON_LABEL, [r for r in releases if r.day <= last_soon]),
        (UPCOMING_LATER_LABEL, [r for r in releases if r.day > last_soon]),
    )
    return [(label, rows) for label, rows in groups if rows]
