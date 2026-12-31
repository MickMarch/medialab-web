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
from medialab_web.constants import BEST_DOWNLOAD_TIMEOUT_SECONDS
from medialab_web.schemas.errors import GatewayError

_COMING_UP_PATH = f"{API_PREFIX}/coming-up"
_ATTENTION_PATH = f"{API_PREFIX}/attention"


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

    async def attention(self) -> list[AttentionItem] | None:
        """What needs the person who asks."""
        response = self._parse(AttentionResponse, await self._get(_ATTENTION_PATH))
        return None if response is None else response.items

    async def deal_with(
        self, item_id: str, action: AttentionAction
    ) -> AttentionResult | GatewayError | None:
        data = await self._post_or_error(
            f"{_ATTENTION_PATH}/{item_id}/{action.value}", timeout=BEST_DOWNLOAD_TIMEOUT_SECONDS
        )
        return data if isinstance(data, GatewayError) else self._parse(AttentionResult, data)

    async def done_with(self, item_id: str) -> AttentionResult | GatewayError | None:
        """Tell the admins that a title is not needed anymore."""
        data = await self._post_or_error(f"{API_PREFIX}/library/{item_id}/done-with")
        return data if isinstance(data, GatewayError) else self._parse(AttentionResult, data)
