import httpx
from medialab_contracts import (
    API_PREFIX,
    CancelResult,
    ComingUpResponse,
    MediaType,
    OverLimitDecision,
)

from medialab_web.client._base import _BaseClient
from medialab_web.constants import BEST_DOWNLOAD_TIMEOUT_SECONDS
from medialab_web.schemas.errors import GatewayError

_COMING_UP_PATH = f"{API_PREFIX}/coming-up"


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

    async def decide_over_limit(
        self, media_type: MediaType, tmdb_id: int, decision: OverLimitDecision
    ) -> bool | GatewayError:
        """An admin's answer; ``False`` when the gateway did not answer."""
        data = await self._post_or_error(
            f"{_COMING_UP_PATH}/{media_type.value}/{tmdb_id}/over-limit",
            json=decision.model_dump(mode="json"),
            expected_status=httpx.codes.NO_CONTENT,
            timeout=BEST_DOWNLOAD_TIMEOUT_SECONDS,
        )
        return data if isinstance(data, GatewayError) else data is not None
