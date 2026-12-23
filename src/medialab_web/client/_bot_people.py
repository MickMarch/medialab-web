from medialab_contracts import API_PREFIX, BotPeopleResponse, BotPerson

from medialab_web.client._base import _BaseClient

_PEOPLE_PATH = f"{API_PREFIX}/bot/people"


class _BotPeopleMixin(_BaseClient):
    async def get_bot_people(self) -> BotPeopleResponse | None:
        return self._parse(BotPeopleResponse, await self._get(_PEOPLE_PATH))

    async def approve_bot_person(self, discord_user_id: str) -> BotPerson | None:
        data = await self._post(f"{_PEOPLE_PATH}/{discord_user_id}/approve")
        return self._parse(BotPerson, data)

    async def remove_bot_person(self, discord_user_id: str) -> bool:
        return await self._delete_no_content(f"{_PEOPLE_PATH}/{discord_user_id}")
