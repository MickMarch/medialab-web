"""A poster card's fields as they round-trip through hx-vals and forms."""

from medialab_contracts import (
    DiscoverItem,
    FollowLevel,
    TitleDetail,
    WatchlistAddRequest,
    WatchlistItem,
    WatchlistKind,
)
from pydantic import field_validator

from medialab_web.media import from_tmdb_media_type
from medialab_web.schemas.tmdb import TmdbSearchResult


def _level(item: WatchlistItem) -> FollowLevel | None:
    options = item.follow or item.movie
    return FollowLevel.of(options.paused) if options else None


class CardItem(DiscoverItem):
    """``DiscoverItem`` read from a form or query string, where a missing
    year, poster or watchlist kind arrives as an empty string."""

    @field_validator(
        "year", "poster_path", "watchlist_kind", "follow_level", "country", mode="before"
    )
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        return value or None

    @classmethod
    def from_watchlist(cls, item: WatchlistItem) -> "CardItem":
        return cls.model_validate(
            {
                **item.model_dump(exclude={"added_at", "kind", "follow", "movie"}),
                "on_watchlist": True,
                "watchlist_kind": item.kind,
                "follow_level": _level(item),
            }
        )

    @classmethod
    def from_title(cls, title: TitleDetail) -> "CardItem":
        return cls.model_validate(title.model_dump(include=set(DiscoverItem.model_fields)))

    @classmethod
    def from_search(cls, result: TmdbSearchResult) -> "CardItem":
        """A title search result as a card; the caller has checked its media type."""
        return cls.model_validate(
            {
                **result.model_dump(exclude={"media_type"}),
                "media_type": from_tmdb_media_type(result.media_type),
            }
        )

    @property
    def following(self) -> bool:
        return self.watchlist_kind is WatchlistKind.FOLLOWING

    @property
    def followed_level(self) -> FollowLevel | None:
        """``None`` for a title nobody follows."""
        return (self.follow_level or FollowLevel.DOWNLOAD) if self.following else None

    def as_listed(self, item: WatchlistItem | None) -> "CardItem":
        """The card once the list has it as ``item``, or no longer has it."""
        return self.model_copy(
            update={
                "on_watchlist": item is not None,
                "watchlist_kind": item.kind if item else None,
                "follow_level": _level(item) if item else None,
            }
        )

    def watchlist_request(self) -> WatchlistAddRequest:
        return WatchlistAddRequest(
            title=self.title, year=self.year, poster_path=self.poster_path, overview=self.overview
        )
