"""Watchlist forms and the gateway responses medialab-contracts does not model."""

from typing import Annotated

from medialab_contracts import (
    DEFAULT_FOLLOW_RESOLUTION,
    PICK_RESOLUTIONS,
    FollowLevel,
    FollowRequest,
    FollowStart,
    MovieFollowRequest,
    MovieQuality,
    NumberingMode,
    SeasonFollowState,
    ShowBrowseResponse,
    WatchlistItem,
)
from pydantic import BaseModel, Field, field_validator

from medialab_web.constants import (
    MIN_TARGETABLE_SEASON,
    NUMBERING_CHOICE_AUTO,
    NUMBERING_CHOICE_PATTERN,
    NUMBERING_GROUP_PREFIX,
    SHOW_PART_STARTS,
    ShowPart,
)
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


class TitleForm(CardItem):
    """A card's fields plus what was chosen for it."""

    @property
    def card(self) -> CardItem:
        return CardItem.model_validate(self.model_dump(include=set(CardItem.model_fields)))


class LevelForm(TitleForm):
    """The level picked for a title, on the list or not."""

    level: FollowLevel = FollowLevel.DOWNLOAD


class KeepAddingForm(TitleForm):
    on: bool = False
    """A switch that is off sends nothing."""


class MovieOptionsForm(TitleForm):
    quality: MovieQuality = MovieQuality.HOME
    resolution: str = DEFAULT_FOLLOW_RESOLUTION

    def request(self) -> MovieFollowRequest:
        """Without a level, which stays."""
        return MovieFollowRequest(quality=self.quality, resolution=self.resolution)


class ChosenParts(BaseModel):
    """What the form shows as chosen."""

    part: ShowPart | None = ShowPart.WHOLE
    """``None`` for a start that the form does not offer."""
    seasons: list[int] = []
    new_episodes: bool | None = None
    """``None`` leaves it to the show: on while it is running."""
    resolution: str | None = None
    numbering: str = NUMBERING_CHOICE_AUTO
    prefer_multi_audio: bool = False
    is_change: bool = False

    @classmethod
    def of(cls, listed: WatchlistItem | None) -> "ChosenParts":
        follow = listed.follow if listed else None
        if follow is None:
            return cls()
        parts = {mode: part for part, mode in SHOW_PART_STARTS.items()}
        numbering = follow.numbering.value
        if follow.numbering is NumberingMode.GROUP:
            numbering = f"{NUMBERING_GROUP_PREFIX}{follow.episode_group_id}"
        options = {
            "resolution": follow.resolution,
            "numbering": numbering,
            "prefer_multi_audio": follow.prefer_multi_audio,
        }
        if follow.paused:
            # Nothing is added yet, so the seasons are asked as for a new show.
            return cls.model_validate(options)
        return cls(
            part=parts.get(follow.start.mode),
            seasons=follow.start.seasons,
            new_episodes=follow.new_episodes,
            is_change=True,
            **options,
        )


class AddShowForm(TitleForm):
    """What to add of a show, as submitted."""

    part: ShowPart = ShowPart.WHOLE
    seasons: list[Annotated[int, Field(ge=MIN_TARGETABLE_SEASON)]] = []
    keep_adding: bool = False
    resolution: str | None = None
    """``None`` leaves it to the settings."""
    numbering: str = Field(default=NUMBERING_CHOICE_AUTO, pattern=NUMBERING_CHOICE_PATTERN)
    """``auto``, ``tmdb`` or ``group:<episode group id>``."""
    prefer_multi_audio: bool = False

    @field_validator("resolution", mode="before")
    @classmethod
    def _blank_resolution_is_none(cls, value: object) -> object:
        return value or None

    @field_validator("resolution")
    @classmethod
    def _resolution_is_known(cls, value: str | None) -> str | None:
        if value is not None and value not in PICK_RESOLUTIONS:
            raise ValueError("not a resolution that is offered")
        return value

    def request(self) -> FollowRequest:
        chosen = self.seasons if self.part is ShowPart.SEASONS else []
        options: dict[str, object] = {"resolution": self.resolution} if self.resolution else {}
        return FollowRequest(
            start=FollowStart(mode=SHOW_PART_STARTS[self.part], seasons=chosen),
            new_episodes=self.keep_adding or self.part is ShowPart.NEW,
            prefer_multi_audio=self.prefer_multi_audio,
            level=FollowLevel.DOWNLOAD,
            **options,
            **self._numbering_fields(),
        )

    def _numbering_fields(self) -> dict[str, object]:
        if self.numbering.startswith(NUMBERING_GROUP_PREFIX):
            return {
                "numbering": NumberingMode.GROUP,
                "episode_group_id": self.numbering.removeprefix(NUMBERING_GROUP_PREFIX),
            }
        return {"numbering": NumberingMode(self.numbering)}
