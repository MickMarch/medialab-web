from medialab_contracts import (
    API_PREFIX,
    CreditKind,
    CreditSort,
    MediaType,
    PeopleSearchResponse,
    PersonCreditsPage,
    SuggestionsResponse,
    SuggestKind,
    TitleDetail,
)

from medialab_web.client._base import _BaseClient


class _PeopleMixin(_BaseClient):
    """Title pages, person pages and people search. None covers a title or
    person TMDB does not have, TMDB_UNAVAILABLE and a gateway that is down."""

    async def title_detail(self, media_type: MediaType, tmdb_id: int) -> TitleDetail | None:
        data = await self._get(f"{API_PREFIX}/titles/{media_type.value}/{tmdb_id}")
        return self._parse(TitleDetail, data)

    async def person_page(
        self, person_id: int, *, page: int, page_size: int, sort: CreditSort, kind: CreditKind
    ) -> PersonCreditsPage | None:
        params = {"page": page, "page_size": page_size, "sort": sort.value, "kind": kind.value}
        data = await self._get(f"{API_PREFIX}/people/{person_id}", params=params)
        return self._parse(PersonCreditsPage, data)

    async def suggest(self, query: str, kind: SuggestKind) -> SuggestionsResponse | None:
        params = {"query": query, "kind": kind.value}
        data = await self._get(f"{API_PREFIX}/search/suggest", params=params)
        return self._parse(SuggestionsResponse, data)

    async def search_people(self, query: str, page: int) -> PeopleSearchResponse | None:
        data = await self._get(f"{API_PREFIX}/search/people", params={"query": query, "page": page})
        return self._parse(PeopleSearchResponse, data)
