"""Presentation helpers used by the templates."""

import re
from datetime import UTC, date, datetime
from typing import Protocol
from urllib.parse import quote, quote_plus, urlencode
from zlib import crc32

from markupsafe import Markup, escape
from medialab_contracts import (
    DiscoverItem,
    Episode,
    FollowLevel,
    FollowStart,
    FollowStartMode,
    LibraryFile,
    LibrarySelection,
    MediaType,
    MovieFollowState,
    MovieQuality,
    MovieStage,
    PosterSize,
    TitleDetail,
    poster_url,
)

from medialab_web.constants import (
    ALL_DOWNLOADS_PATH,
    AVATAR_COLOURS,
    COMING_UP_ID_PREFIX,
    COMING_UP_PATH,
    DATE_LENGTH,
    DATETIME_FORMAT,
    ETA_UNDER_A_MINUTE_TEXT,
    ETA_UNKNOWN_TEXT,
    FOLLOW_ACTIONS_ID_PREFIX,
    FOLLOW_BADGE_LABELS,
    IMDB_SEARCH_URL,
    IMDB_TITLE_URL,
    JOB_ROW_ID_PREFIX,
    LIBRARY_ROW_ID_PREFIX,
    MINUTES_PER_HOUR,
    MOVIE_STAGE_TEXT,
    NEVER_TEXT,
    NOT_CHECKED_TEXT,
    PEOPLE_PATH,
    PERSON_PICTURE_PATH,
    RELEASE_CODE_SEPARATOR,
    RELEASE_NAME_SEPARATORS,
    ROTTEN_TOMATOES_SEARCH_URL,
    SECONDS_PER_DAY,
    SECONDS_PER_HOUR,
    SECONDS_PER_MINUTE,
    SHORT_ID_LENGTH,
    SHOW_PART_LABELS,
    SHOWS_PATH,
    SORT_IGNORED_ARTICLES,
    STATUS_DONE,
    TITLES_PATH,
    WAITING_FOR_CINEMAS_TEXT,
    YOUTUBE_THUMBNAIL_URL_TEMPLATE,
    ShowPart,
)
from medialab_web.media import from_tmdb_media_type
from medialab_web.schemas.jobs import JobView


class _Pictured(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def picture_tag(self) -> str | None: ...


class _Titled(Protocol):
    """Anything with a TMDB id and a media type: a card, a search result, a job."""

    tmdb_id: int
    media_type: str | MediaType


class _FromSomewhere(Protocol):
    """A title that may share its name with another."""

    year: str | None
    country: str | None


_GB = 1024**3
_MB = 1024**2
_KB = 1024


def job_title(job: JobView) -> str:
    """``Title (Year)`` when resolved, else the release name."""
    if job.resolved_title:
        return (
            f"{job.resolved_title} ({job.resolved_year})"
            if job.resolved_year
            else job.resolved_title
        )
    return job.release_name


def movie_status(movie: MovieFollowState) -> str:
    """Where a movie stands, with the date it waits for when TMDB has one."""
    if movie.paused and movie.stage in (MovieStage.WAITING, MovieStage.SEARCHING):
        return FOLLOW_BADGE_LABELS[FollowLevel.UPDATES]
    if movie.stage is not MovieStage.WAITING:
        return MOVIE_STAGE_TEXT[movie.stage]
    if movie.last_checked_at is None:
        return NOT_CHECKED_TEXT
    cinema, home = movie.availability.cinema_date, movie.availability.home_date
    if movie.quality is MovieQuality.CAM_FIRST and cinema and cinema > datetime.now(UTC).date():
        return WAITING_FOR_CINEMAS_TEXT.format(date=cinema.isoformat())
    text = MOVIE_STAGE_TEXT[movie.stage]
    return f"{text} on {home.isoformat()}" if home else text


def short_date(iso: str) -> str:
    return iso[:DATE_LENGTH]


def format_size(num_bytes: int) -> str:
    if num_bytes >= _GB:
        return f"{num_bytes / _GB:.2f} GB"
    return f"{num_bytes / _MB:.0f} MB"


def file_size(num_bytes: int) -> str:
    """For sizes that are often tiny, where "0 MB" would look like a mistake."""
    return format_size(num_bytes) if num_bytes >= _MB else "under 1 MB"


def format_speed(bytes_per_second: int) -> str:
    """``1.2 MB/s`` at or above a megabyte per second, else whole ``KB/s``."""
    if bytes_per_second >= _MB:
        return f"{bytes_per_second / _MB:.1f} MB/s"
    return f"{bytes_per_second / _KB:.0f} KB/s"


def format_eta(seconds: int | None) -> str:
    """``12m`` under an hour, ``3h 05m`` under a day, else ``2d 4h``; ``-`` when unknown."""
    if seconds is None:
        return ETA_UNKNOWN_TEXT
    if seconds < SECONDS_PER_MINUTE:
        return ETA_UNDER_A_MINUTE_TEXT
    if seconds < SECONDS_PER_HOUR:
        return f"{seconds // SECONDS_PER_MINUTE}m"
    if seconds < SECONDS_PER_DAY:
        hours, rest = divmod(seconds, SECONDS_PER_HOUR)
        return f"{hours}h {rest // SECONDS_PER_MINUTE:02d}m"
    days, rest = divmod(seconds, SECONDS_PER_DAY)
    return f"{days}d {rest // SECONDS_PER_HOUR}h"


def format_percent(fraction: float) -> str:
    return f"{fraction:.0%}"


def breakable(name: str) -> Markup:
    """Escaped ``name`` with a ``<wbr>`` after each separator so it wraps between tokens."""
    return Markup("").join(
        escape(char) + Markup("<wbr>") if char in RELEASE_NAME_SEPARATORS else escape(char)
        for char in name
    )


def poster_src(poster_path: str | None, size: PosterSize = PosterSize.GRID) -> str | None:
    return poster_url(poster_path, size)


def show_url(tmdb_id: int) -> str:
    return f"{SHOWS_PATH}/{tmdb_id}"


def browse_url(item: _Titled) -> str | None:
    """The show page for a show; None for a movie, so cards render no Browse link."""
    raw = item.media_type.value if isinstance(item.media_type, MediaType) else item.media_type
    if from_tmdb_media_type(raw) is MediaType.SHOW:
        return show_url(item.tmdb_id)
    return None


def job_url(job_id: str) -> str:
    """All downloads, anchored at the row of ``job_id``."""
    return f"{ALL_DOWNLOADS_PATH}#{JOB_ROW_ID_PREFIX}{job_id}"


def coming_up_id(item: _Titled) -> str:
    """The card of a title on Coming Up."""
    media_type, tmdb_id = title_url(item).split("/")[-2:]
    return f"{COMING_UP_ID_PREFIX}{media_type}-{tmdb_id}"


def coming_up_url(item: _Titled) -> str:
    return f"{COMING_UP_PATH}#{coming_up_id(item)}"


def short_id(job_id: str) -> str:
    """The leading characters of a job id, enough to tell rows apart in a link."""
    return job_id[:SHORT_ID_LENGTH]


def redo_vals(job: JobView) -> dict[str, object]:
    """``job`` as the hx-vals of its Redo button: the torrent step's query
    fields, with season and episode present only when the job has them, and
    ``failed`` when the job is flagged rather than done."""
    vals: dict[str, object] = {
        "tmdb_id": job.tmdb_id,
        "title": job.resolved_title or job.release_name,
        "year": str(job.resolved_year) if job.resolved_year else "",
        "media_type": job.media_type.value,
    }
    if job.season is not None:
        vals["season"] = job.season
    if job.episode is not None:
        vals["episode"] = job.episode
    if job.status != STATUS_DONE:
        vals["failed"] = 1
    return vals


def episode_code(episode: Episode) -> str:
    """``S01E48``, or ``S01E48 \u00b7 S03E01`` when the show's numbering maps the
    episode to a different release code."""
    code = scope_code(episode.season, episode.episode)
    release_season = getattr(episode, "release_season", None)
    release_episode = getattr(episode, "release_episode", None)
    if release_season is None or release_episode is None:
        return code
    if (release_season, release_episode) == (episode.season, episode.episode):
        return code
    return f"{code}{RELEASE_CODE_SEPARATOR}{scope_code(release_season, release_episode)}"


def scope_code(season: int, episode: int | None) -> str:
    """``S01E02``, or ``S01`` for a whole season."""
    return f"S{season:02d}" + ("" if episode is None else f"E{episode:02d}")


def follow_start_text(start: FollowStart) -> str:
    """What is added of a show as its card reads it: ``Only new episodes``,
    ``Seasons 1, 2``, ``From S02E03`` or ``The whole show``."""
    if (
        start.mode is FollowStartMode.FROM
        and start.season is not None
        and start.episode is not None
    ):
        return f"From {scope_code(start.season, start.episode)}"
    if start.mode is FollowStartMode.SEASONS:
        numbers = ", ".join(str(season) for season in start.seasons)
        return f"Season{'' if len(start.seasons) == 1 else 's'} {numbers}"
    if start.mode is FollowStartMode.BEGINNING:
        return SHOW_PART_LABELS[ShowPart.WHOLE]
    return SHOW_PART_LABELS[ShowPart.NEW]


def when(moment: datetime | None) -> str:
    """A timestamp to the minute, or ``never``."""
    return moment.strftime(DATETIME_FORMAT) if moment else NEVER_TEXT


def when_here(moment: datetime | None) -> str:
    """The same in the time of the household."""
    return when(moment and moment.astimezone())


def origin_text(item: _FromSomewhere, always_year: bool = False) -> str:
    """``UK, 2015`` for a show that shares its name, else at most the year."""
    if not item.country and not always_year:
        return ""
    return ", ".join(part for part in (item.country, item.year) if part)


def card_vals(item: DiscoverItem) -> dict[str, object]:
    """``item`` as hx-vals: a missing value is sent as an empty string, since
    htmx would otherwise send the literal text ``null``."""
    return {k: "" if v is None else v for k, v in item.model_dump(mode="json").items()}


def youtube_thumbnail_url(key: str) -> str:
    """The medium thumbnail of a YouTube video, from the keyless image host."""
    return YOUTUBE_THUMBNAIL_URL_TEMPLATE.format(key=key)


def title_url(item: _Titled) -> str:
    """The title page of a movie or show."""
    raw = item.media_type.value if isinstance(item.media_type, MediaType) else item.media_type
    media_type = from_tmdb_media_type(raw) or MediaType(raw)
    return f"{TITLES_PATH}/{media_type.value}/{item.tmdb_id}"


def review_links(title: TitleDetail) -> list[tuple[str, str]]:
    """Where else to read about a title. TMDB knows no Rotten Tomatoes id, so
    that one is a search, like IMDb for a title without an id."""
    query = quote_plus(title.title)
    if title.imdb_id:
        imdb = IMDB_TITLE_URL.format(imdb_id=quote(title.imdb_id, safe=""))
    else:
        imdb = IMDB_SEARCH_URL.format(query=query)
    return [("IMDb", imdb), ("Rotten Tomatoes", ROTTEN_TOMATOES_SEARCH_URL.format(query=query))]


def person_url(person_id: int) -> str:
    return f"{PEOPLE_PATH}/{person_id}"


def avatar_class(person_id: str) -> str:
    """The colour behind the first letter of somebody without a picture; always the same."""
    return f"avatar-{crc32(person_id.encode()) % AVATAR_COLOURS}"


def person_picture_url(person: _Pictured) -> str:
    """Another address once the picture changed, so no browser keeps the old one."""
    path = PERSON_PICTURE_PATH.format(person_id=person.id)
    return f"{path}?{urlencode({'v': person.picture_tag or ''})}"


def follow_actions_id(item: _Titled) -> str:
    """The element with a title's state and buttons, wherever it is on the page."""
    media_type, tmdb_id = title_url(item).split("/")[-2:]
    return f"{FOLLOW_ACTIONS_ID_PREFIX}{media_type}-{tmdb_id}"


def runtime_text(minutes: int | None) -> str:
    """``2h 47m`` for 167 minutes; empty when unknown."""
    if not minutes:
        return ""
    hours, rest = divmod(minutes, MINUTES_PER_HOUR)
    return f"{hours}h {rest}m" if hours else f"{rest}m"


def long_date(iso: str) -> str:
    """ "1956-07-09" as "July 9, 1956"; anything else unchanged."""
    try:
        day = date.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{day:%B} {day.day}, {day.year}"


def sort_title(title: str) -> str:
    """As a shelf orders it: case and a leading article do not count."""
    lowered = title.casefold()
    article = next((a for a in SORT_IGNORED_ARTICLES if lowered.startswith(a)), "")
    return lowered[len(article) :]


def file_code(file: LibraryFile) -> str:
    """``S01E02``, or ``S01E02-E03`` for a file that holds both."""
    code = scope_code(file.season or 0, file.episode)
    if file.episode is None or (file.episode_end or 0) <= file.episode:
        return code
    return f"{code}-E{file.episode_end:02d}"


def file_name(host_path: str) -> str:
    """The last part of a path as Windows or Linux writes it."""
    return re.split(r"[\\/]", host_path)[-1]


def library_row_id(item_id: str, season: int | None = None, episode: int | None = None) -> str:
    """The element of a title, one of its seasons, or one episode."""
    scope = "" if season is None else f"-{scope_code(season, episode)}"
    return f"{LIBRARY_ROW_ID_PREFIX}{item_id}{scope}"


def selection_name(title: str, selection: LibrarySelection) -> str:
    if selection.season is None:
        return title if selection.path is None else file_name(selection.path)
    return f"{title} {scope_code(selection.season, selection.episode)}"
