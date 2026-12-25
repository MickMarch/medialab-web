"""Watchlist forms and the gateway responses medialab-contracts does not model."""

from enum import Enum

from medialab_contracts import (
    DEFAULT_FOLLOW_RESOLUTION,
    FollowLevel,
    FollowRequest,
    FollowStart,
    FollowStartMode,
    MovieFollowRequest,
    MovieQuality,
    NumberingMode,
    SeasonFollowState,
    ShowBrowseResponse,
)
from pydantic import BaseModel, field_validator

from medialab_web.constants import NUMBERING_CHOICE_AUTO, NUMBERING_GROUP_PREFIX
from medialab_web.schemas.discover import CardItem


class FollowCheckResponse(BaseModel):
    """Answer of ``.../follow/check``: the episode codes or the
    release submitted."""

    submitted: list[str] = []


class FollowedShowView(ShowBrowseResponse):
    """Answer of ``GET /watchlist/show/{tmdb_id}/episodes``: the show view
    plus the per-season pack state of every season that has one."""

    seasons_follow: list[SeasonFollowState] = []

    def season_states(self) -> dict[int, SeasonFollowState]:
        return {state.season: state for state in self.seasons_follow}


class FollowView(str, Enum):
    """Where the picker was opened: inline in a title's actions, or on a card
    of the watchlist page. Either one re-renders."""

    INLINE = "inline"
    CARD = "card"


class FollowCard(CardItem):
    """A card plus where its follow picker lives; the picker and its Cancel
    carry both."""

    view: FollowView = FollowView.INLINE

    @property
    def card(self) -> CardItem:
        return CardItem.model_validate(self.model_dump(include=set(CardItem.model_fields)))


class LevelForm(FollowCard):
    """The other level picked for a followed title."""

    level: FollowLevel


class FollowForm(FollowCard):
    """The picker as submitted: the card, the view, and the options of its kind."""

    level: FollowLevel | None = None
    """``None`` keeps the level of a followed title."""
    quality: MovieQuality = MovieQuality.HOME
    mode: FollowStartMode = FollowStartMode.NEW_ONLY
    season: int | None = None
    episode: int | None = None
    resolution: str = DEFAULT_FOLLOW_RESOLUTION
    numbering: str = NUMBERING_CHOICE_AUTO
    """``auto``, ``tmdb`` or ``group:<episode group id>``."""
    prefer_multi_audio: bool = False

    @field_validator("season", "episode", mode="before")
    @classmethod
    def _blank_scope_is_none(cls, value: object) -> object:
        return value or None

    def movie_request(self) -> MovieFollowRequest:
        return MovieFollowRequest(
            quality=self.quality, resolution=self.resolution, level=self.level
        )

    def follow_request(self) -> FollowRequest:
        """The gateway body; season and episode only count for a ``from`` start."""
        scoped = self.mode is FollowStartMode.FROM
        return FollowRequest(
            start=FollowStart(
                mode=self.mode,
                season=self.season if scoped else None,
                episode=self.episode if scoped else None,
            ),
            resolution=self.resolution,
            **self._numbering_fields(),
            prefer_multi_audio=self.prefer_multi_audio,
            level=self.level,
        )

    def _numbering_fields(self) -> dict[str, object]:
        if self.numbering.startswith(NUMBERING_GROUP_PREFIX):
            return {
                "numbering": NumberingMode.GROUP,
                "episode_group_id": self.numbering.removeprefix(NUMBERING_GROUP_PREFIX),
            }
        return {"numbering": NumberingMode(self.numbering)}
