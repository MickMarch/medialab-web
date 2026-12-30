import httpx
from medialab_contracts import (
    API_PREFIX,
    NotificationCountResponse,
    NotificationsResponse,
    NotificationsSeenRequest,
)

from medialab_web.client._base import _BaseClient, logger

_NOTIFICATIONS_PATH = f"{API_PREFIX}/notifications"
# On every page, which does not wait for it.
_COUNT_TIMEOUT_SECONDS = 5.0


class _NotificationsMixin(_BaseClient):
    async def notifications(self) -> NotificationsResponse | None:
        return self._parse(NotificationsResponse, await self._get(_NOTIFICATIONS_PATH))

    async def new_notifications(self) -> int:
        """How many are new; 0 when the gateway does not say."""
        data = await self._get(f"{_NOTIFICATIONS_PATH}/count", timeout=_COUNT_TIMEOUT_SECONDS)
        found = self._parse(NotificationCountResponse, data)
        return found.new if found is not None else 0

    async def notifications_seen(self, up_to: int) -> None:
        body = NotificationsSeenRequest(up_to=up_to).model_dump()
        try:
            await self._http.post(f"{_NOTIFICATIONS_PATH}/seen", json=body)
        except httpx.HTTPError:
            # They stay new until the next visit.
            logger.warning("Notifications not marked as seen")
