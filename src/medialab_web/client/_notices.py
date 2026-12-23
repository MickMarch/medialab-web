from medialab_contracts import API_PREFIX, NoticesResponse

from medialab_web.client._base import _BaseClient

_NOTICES_PATH = f"{API_PREFIX}/notices"


class _NoticesMixin(_BaseClient):
    async def get_notices(self) -> NoticesResponse | None:
        data = await self._get(_NOTICES_PATH)
        return self._parse(NoticesResponse, data)

    async def retry_notice(self, notice_id: int) -> bool:
        return await self._post_no_content(f"{_NOTICES_PATH}/{notice_id}/retry")

    async def send_test_notice(self) -> bool:
        return await self._post_no_content(f"{_NOTICES_PATH}/test")

    async def start_notices_for(self, recipient_id: str) -> bool:
        return await self._put_no_content(f"{_NOTICES_PATH}/recipients/{recipient_id}")

    async def stop_notices_for(self, recipient_id: str) -> bool:
        return await self._delete_no_content(f"{_NOTICES_PATH}/recipients/{recipient_id}")
