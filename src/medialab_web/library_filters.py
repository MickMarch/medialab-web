"""Sorting and filtering the Library page. Everything chosen is in the address."""

from collections.abc import Callable, Iterable
from enum import StrEnum
from typing import Any
from urllib.parse import urlencode

from medialab_contracts import LibraryTitle, MediaType
from pydantic import BaseModel, Field, model_validator

from medialab_web import format as fmt
from medialab_web.constants import LIBRARY_PATH


class LibrarySort(StrEnum):
    TITLE = "title"
    NEWEST = "newest"
    LARGEST = "largest"
    YEAR = "year"
    RATING = "rating"
    LENGTH = "length"


class Watched(StrEnum):
    YES = "yes"
    NO = "no"


class Length(StrEnum):
    SHORT = "short"
    MEDIUM = "medium"
    LONG = "long"


class ShowStatus(StrEnum):
    RUNNING = "running"
    ENDED = "ended"


SORT_LABELS = {
    LibrarySort.TITLE: "Name",
    LibrarySort.NEWEST: "Date added",
    LibrarySort.LARGEST: "Size",
    LibrarySort.YEAR: "Release year",
    LibrarySort.RATING: "Rating",
    LibrarySort.LENGTH: "Length",
}
# As a sort starts, and reversed.
DIRECTION_LABELS = {
    LibrarySort.TITLE: ("A to Z", "Z to A"),
    LibrarySort.NEWEST: ("Newest first", "Oldest first"),
    LibrarySort.LARGEST: ("Largest first", "Smallest first"),
    LibrarySort.YEAR: ("Newest first", "Oldest first"),
    LibrarySort.RATING: ("Highest first", "Lowest first"),
    LibrarySort.LENGTH: ("Shortest first", "Longest first"),
}
_STARTS_LOW = frozenset({LibrarySort.TITLE, LibrarySort.LENGTH})
_SORT_VALUES: dict[LibrarySort, Callable[[LibraryTitle], Any]] = {
    LibrarySort.TITLE: lambda t: fmt.sort_title(t.title),
    LibrarySort.NEWEST: lambda t: t.added_at and t.added_at.timestamp(),
    LibrarySort.LARGEST: lambda t: t.size_bytes or None,
    LibrarySort.YEAR: lambda t: t.year,
    LibrarySort.RATING: lambda t: t.rating or None,
    LibrarySort.LENGTH: lambda t: t.runtime_minutes,
}
WATCHED_LABELS = {Watched.YES: "Watched", Watched.NO: "Not watched"}
STATUS_LABELS = {ShowStatus.RUNNING: "Still running", ShowStatus.ENDED: "Ended"}
_MEDIUM_FROM_MINUTES, _MEDIUM_TO_MINUTES = 90, 120
LENGTH_LABELS = {
    Length.SHORT: "Under 90 minutes",
    Length.MEDIUM: "90 to 120 minutes",
    Length.LONG: "Over 2 hours",
}
_QUALITY_ORDER = ("4K", "1080p", "720p", "SD")
_OLDEST_YEAR, _LATEST_YEAR = 1870, 2200
# Jellyfin's genres of shows hold two of a movie's, and one goes by another name.
_GENRE_PARTS = {
    "Action & Adventure": ("Action", "Adventure"),
    "Sci-Fi & Fantasy": ("Science Fiction", "Fantasy"),
    "War & Politics": ("War", "Politics"),
}


def genres_of(title: LibraryTitle) -> set[str]:
    return {part for genre in title.genres for part in _GENRE_PARTS.get(genre, (genre,))}


def _length_of(title: LibraryTitle) -> Length | None:
    minutes = title.runtime_minutes
    if minutes is None:
        return None
    if minutes < _MEDIUM_FROM_MINUTES:
        return Length.SHORT
    return Length.MEDIUM if minutes <= _MEDIUM_TO_MINUTES else Length.LONG


class Chip(BaseModel):
    label: str
    without: str
    """The page without this one filter."""


class LibraryQuery(BaseModel):
    media_type: MediaType | None = None
    sort: LibrarySort = LibrarySort.TITLE
    reverse: bool = False
    genre: list[str] = []
    person: list[str] = []
    watched: Watched | None = None
    quality: list[str] = []
    year_from: int | None = Field(default=None, ge=_OLDEST_YEAR, le=_LATEST_YEAR)
    year_to: int | None = Field(default=None, ge=_OLDEST_YEAR, le=_LATEST_YEAR)
    length: Length | None = None
    status: ShowStatus | None = None

    @model_validator(mode="before")
    @classmethod
    def _without_empty_fields(cls, data: Any) -> Any:
        """A form sends every field, also those left open."""
        if not isinstance(data, dict):
            return data
        chosen = {
            key: [v for v in value if v != ""] if isinstance(value, list) else value
            for key, value in data.items()
        }
        return {key: value for key, value in chosen.items() if value not in ("", [])}

    @model_validator(mode="after")
    def _only_what_applies(self) -> "LibraryQuery":
        """Length is of a movie and status of a show, so the other kind has none."""
        if self.media_type is MediaType.SHOW:
            self.length = None
            if self.sort is LibrarySort.LENGTH:
                self.sort, self.reverse = LibrarySort.TITLE, False
        if self.media_type is MediaType.MOVIE:
            self.status = None
        self.genre = list(dict.fromkeys(self.genre))
        self.person = list(dict.fromkeys(self.person))
        self.quality = list(dict.fromkeys(self.quality))
        return self

    def url(self, **changes: Any) -> str:
        chosen = self.model_copy(update=changes).model_dump(mode="json", exclude_defaults=True)
        query = urlencode(
            {k: "true" if v is True else v for k, v in chosen.items() if v is not None},
            doseq=True,
        )
        return f"{LIBRARY_PATH}?{query}" if query else LIBRARY_PATH

    @property
    def direction_label(self) -> str:
        return DIRECTION_LABELS[self.sort][self.reverse]

    @property
    def chips(self) -> list[Chip]:
        several = [
            Chip(label=value, without=self.url(**{field: [v for v in values if v != value]}))
            for field, values in (
                ("genre", self.genre),
                ("person", self.person),
                ("quality", self.quality),
            )
            for value in values
        ]
        single = [
            ("watched", self.watched and WATCHED_LABELS[self.watched]),
            ("length", self.length and LENGTH_LABELS[self.length]),
            ("status", self.status and STATUS_LABELS[self.status]),
            ("year_from", self.year_from and f"From {self.year_from}"),
            ("year_to", self.year_to and f"Up to {self.year_to}"),
        ]
        return several + [
            Chip(label=label, without=self.url(**{field: None})) for field, label in single if label
        ]

    @property
    def cleared(self) -> str:
        return LibraryQuery(media_type=self.media_type, sort=self.sort, reverse=self.reverse).url()

    def _allows(self, title: LibraryTitle) -> bool:
        return (
            self.media_type in (None, title.media_type)
            and set(self.genre) <= genres_of(title)
            and set(self.person) <= set(title.people)
            and (not self.quality or title.resolution in self.quality)
            and (self.watched is None or title.is_watched is (self.watched is Watched.YES))
            and (self.year_from is None or (title.year or 0) >= self.year_from)
            and (self.year_to is None or (title.year or _LATEST_YEAR + 1) <= self.year_to)
            and (self.length is None or _length_of(title) is self.length)
            and (self.status is None or title.is_ended is (self.status is ShowStatus.ENDED))
        )

    def apply(self, titles: Iterable[LibraryTitle]) -> list[LibraryTitle]:
        """What is asked for, in order; titles without the value come last either way."""
        value = _SORT_VALUES[self.sort]
        by_name = sorted(
            (t for t in titles if self._allows(t)), key=lambda t: fmt.sort_title(t.title)
        )
        known = [t for t in by_name if value(t) is not None]
        highest_first = (self.sort in _STARTS_LOW) == self.reverse
        known.sort(key=value, reverse=highest_first)
        return known + [t for t in by_name if value(t) is None]


class FilterChoices(BaseModel):
    """What there is to choose from in this library."""

    genres: list[str]
    people: list[str]
    qualities: list[str]


def choices_of(titles: list[LibraryTitle], query: LibraryQuery) -> FilterChoices:
    shown = [t for t in titles if query.media_type in (None, t.media_type)]
    qualities = {t.resolution for t in shown} | set(query.quality)
    return FilterChoices(
        genres=sorted({g for t in shown for g in genres_of(t)} | set(query.genre)),
        people=sorted({p for t in shown for p in t.people}, key=str.casefold),
        qualities=[quality for quality in _QUALITY_ORDER if quality in qualities],
    )
