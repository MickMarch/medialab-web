from urllib.parse import urlencode

import httpx
from medialab_contracts import (
    API_PREFIX,
    AttentionAction,
    AttentionItem,
    AttentionResponse,
    AttentionResult,
    CancelResult,
    ComingUpResponse,
    MediaType,
)

from medialab_web.client._base import _BaseClient
from medialab_web.constants import SEARCH_AND_START_TIMEOUT_SECONDS
from medialab_web.schemas.errors import GatewayError

_COMING_UP_PATH = f"{API_PREFIX}/coming-up"
_ATTENTION_PATH = f"{API_PREFIX}/attention"


def _add_path(media_type: MediaType, tmdb_id: int, season: int | None, episode: int | None) -> str:
    scope = {"season": season, "episode": episode}
    query = urlencode({name: value for name, value in scope.items() if value is not None})
    path = f"{API_PREFIX}/titles/{media_type.value}/{tmdb_id}/add"
    return f"{path}?{query}" if query else path


class _ComingUpMixin(_BaseClient):
    async def coming_up(self) -> ComingUpResponse | None:
        """What needs attention, and a card per title by group."""
        return self._parse(ComingUpResponse, await self._get(_COMING_UP_PATH))

    async def cancel_title(
        self, media_type: MediaType, tmdb_id: int
    ) -> CancelResult | GatewayError | None:
        """Off the list, and its unfinished downloads deleted."""
        data = await self._delete_or_error(
            f"{_COMING_UP_PATH}/{media_type.value}/{tmdb_id}", timeout=self._torrent_search_timeout
        )
        return data if isinstance(data, GatewayError) else self._parse(CancelResult, data)

    async def add_to_library(
        self, media_type: MediaType, tmdb_id: int, season: int | None, episode: int | None
    ) -> bool:
        """A title, or one season or episode; whether it was written down."""
        path = _add_path(media_type, tmdb_id, season, episode)
        answer = await self._post_or_error(path, expected_status=httpx.codes.NO_CONTENT)
        return answer is not None and not isinstance(answer, GatewayError)

    async def undo_add(
        self, media_type: MediaType, tmdb_id: int, season: int | None, episode: int | None
    ) -> CancelResult | GatewayError | None:
        data = await self._delete_or_error(
            _add_path(media_type, tmdb_id, season, episode), timeout=self._torrent_search_timeout
        )
        return data if isinstance(data, GatewayError) else self._parse(CancelResult, data)

    async def attention(self) -> list[AttentionItem] | None:
        """What needs the person who asks."""
        response = self._parse(AttentionResponse, await self._get(_ATTENTION_PATH))
        return None if response is None else response.items

    async def deal_with(
        self, item_id: str, action: AttentionAction
    ) -> AttentionResult | GatewayError | None:
        data = await self._post_or_error(
            f"{_ATTENTION_PATH}/{item_id}/{action.value}", timeout=SEARCH_AND_START_TIMEOUT_SECONDS
        )
        return data if isinstance(data, GatewayError) else self._parse(AttentionResult, data)

    async def done_with(self, item_id: str) -> AttentionResult | GatewayError | None:
        """Tell the admins that a title is not needed anymore."""
        data = await self._post_or_error(f"{API_PREFIX}/library/{item_id}/done-with")
        return data if isinstance(data, GatewayError) else self._parse(AttentionResult, data)
