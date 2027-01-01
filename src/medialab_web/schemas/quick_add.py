from medialab_contracts import MediaType
from pydantic import BaseModel, Field, field_validator

_NAME_MAX = 300


class QuickAdd(BaseModel):
    """What one tap adds: a title, or one season or episode of it."""

    media_type: MediaType
    tmdb_id: int
    season: int | None = Field(default=None, ge=0)
    episode: int | None = Field(default=None, ge=0)
    name: str = Field(default="", max_length=_NAME_MAX)

    @field_validator("season", "episode", mode="before")
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        return None if value == "" else value
