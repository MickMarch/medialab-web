import httpx
from medialab_contracts import (
    API_PREFIX,
    LeftoversRemoveRequest,
    LeftoversRemoveResult,
    LeftoversResponse,
    LibraryDeleteRequest,
    LibraryDeleteResult,
    LibraryDeletionPlan,
    LibraryFilesResponse,
    LibraryPlansRequest,
    LibraryPlansResponse,
    LibrarySelection,
    LibraryTitlesResponse,
    TidyPreview,
    TidyRun,
    TidyRunRequest,
    TidyRunResponse,
)

from medialab_web.client._base import _BaseClient, logger
from medialab_web.schemas.errors import GatewayError

_LIBRARY_PATH = f"{API_PREFIX}/library"
_LEFTOVERS_PATH = f"{_LIBRARY_PATH}/leftovers"
_TIDY_PATH = f"{_LIBRARY_PATH}/tidy"


class _LibraryMixin(_BaseClient):
    async def list_library(self) -> LibraryTitlesResponse | None:
        """With what the page filters and sorts by."""
        data = await self._get(_LIBRARY_PATH, params={"details": "true"})
        return self._parse(LibraryTitlesResponse, data)

    async def library_files(self, item_id: str) -> LibraryFilesResponse | None:
        data = await self._get(f"{_LIBRARY_PATH}/{item_id}/files")
        return self._parse(LibraryFilesResponse, data)

    async def library_poster(self, item_id: str) -> tuple[bytes, str] | None:
        """The image and its content type; None when there is none."""
        path = f"{_LIBRARY_PATH}/{item_id}/poster"
        try:
            response = await self._http.get(path)
        except httpx.HTTPError:
            logger.warning("GET %s failed with network error", path)
            return None
        if response.status_code != httpx.codes.OK:
            return None
        return response.content, response.headers.get("Content-Type", "")

    async def library_deletion_plan(
        self, selection: LibrarySelection
    ) -> LibraryDeletionPlan | None:
        data = await self._post(f"{_LIBRARY_PATH}/deletion-plan", selection.model_dump(mode="json"))
        return self._parse(LibraryDeletionPlan, data)

    async def library_deletion_plans(
        self, request: LibraryPlansRequest
    ) -> LibraryPlansResponse | None:
        data = await self._post(f"{_LIBRARY_PATH}/deletion-plans", request.model_dump(mode="json"))
        return self._parse(LibraryPlansResponse, data)

    async def delete_from_library(
        self, request: LibraryDeleteRequest
    ) -> LibraryDeleteResult | GatewayError | None:
        data = await self._post_or_error(f"{_LIBRARY_PATH}/delete", request.model_dump(mode="json"))
        if isinstance(data, GatewayError):
            return data
        return self._parse(LibraryDeleteResult, data)

    async def leftovers(self) -> LeftoversResponse | GatewayError | None:
        data = await self._get_or_error(_LEFTOVERS_PATH)
        return data if isinstance(data, GatewayError) else self._parse(LeftoversResponse, data)

    async def remove_leftovers(
        self, request: LeftoversRemoveRequest
    ) -> LeftoversRemoveResult | GatewayError | None:
        data = await self._post_or_error(
            f"{_LEFTOVERS_PATH}/remove", request.model_dump(mode="json")
        )
        return data if isinstance(data, GatewayError) else self._parse(LeftoversRemoveResult, data)

    async def tidy_preview(self) -> TidyPreview | GatewayError | None:
        data = await self._get_or_error(_TIDY_PATH)
        return data if isinstance(data, GatewayError) else self._parse(TidyPreview, data)

    async def tidy_run(self) -> TidyRunResponse | None:
        return self._parse(TidyRunResponse, await self._get(f"{_TIDY_PATH}/run"))

    async def start_tidy(self, request: TidyRunRequest) -> TidyRun | GatewayError | None:
        return await self._tidy_action(_TIDY_PATH, request.model_dump(mode="json"))

    async def continue_tidy(self) -> TidyRun | GatewayError | None:
        return await self._tidy_action(f"{_TIDY_PATH}/run/continue")

    async def undo_tidy(self) -> TidyRun | GatewayError | None:
        return await self._tidy_action(f"{_TIDY_PATH}/run/undo")

    async def _tidy_action(
        self, path: str, json: dict | None = None
    ) -> TidyRun | GatewayError | None:
        data = await self._post_or_error(path, json, expected_status=httpx.codes.ACCEPTED)
        return data if isinstance(data, GatewayError) else self._parse(TidyRun, data)
