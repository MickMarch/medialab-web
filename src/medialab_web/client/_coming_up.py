from medialab_contracts import API_PREFIX, ComingUpResponse

from medialab_web.client._base import _BaseClient


class _ComingUpMixin(_BaseClient):
    async def coming_up(self) -> ComingUpResponse | None:
        """What needs attention, and a card per title by group."""
        return self._parse(ComingUpResponse, await self._get(f"{API_PREFIX}/coming-up"))
