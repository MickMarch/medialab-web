import logging
from collections.abc import Awaitable
from copy import copy
from typing import Any, Self, TypeVar, cast

import httpx
from medialab_contracts import API_KEY_HEADER, PERSON_HEADER, AccessCode
from pydantic import BaseModel, ValidationError

from medialab_web.schemas.errors import GatewayError, NotAllowedError

logger = logging.getLogger(__name__)

ModelT = TypeVar("ModelT", bound=BaseModel)
_CHANGE_TIMEOUT_SECONDS = 30.0
_NOT_ALLOWED_CODES = frozenset({AccessCode.ADMIN_ONLY.value, AccessCode.NOT_YOURS.value})


class _BaseClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        torrent_search_timeout: float = 30.0,
    ) -> None:
        self._transport: httpx.AsyncBaseTransport = httpx.AsyncHTTPTransport()
        self._api_key = api_key
        self._http = self._connect(base_url, {API_KEY_HEADER: api_key})
        self._torrent_search_timeout = torrent_search_timeout
        self._service = self

    def _connect(self, base_url: str, headers: dict[str, str]) -> httpx.AsyncClient:
        """Every client shares the connections of the one transport."""
        return httpx.AsyncClient(
            base_url=base_url, headers=headers, transport=self._transport, trust_env=False
        )

    def for_person(self, caller: str) -> Self:
        """This client, saying with every call who it is for. The gateway decides
        what they may do."""
        client = copy(self)
        headers = {API_KEY_HEADER: self._api_key, PERSON_HEADER: caller}
        client._http = self._connect(str(self._http.base_url), headers)
        return client

    def as_service(self) -> Self:
        """The client for what the page needs for itself, whoever looks at it."""
        return cast(Self, self._service)

    async def _get(
        self, path: str, params: dict | None = None, timeout: float | None = None
    ) -> dict | None:
        try:
            response = await self._http.get(path, params=params or {}, timeout=timeout)
            if response.status_code != httpx.codes.OK:
                logger.warning("GET %s returned %d", path, response.status_code)
                return None
            return response.json()
        except httpx.TimeoutException:
            logger.warning("GET %s timed out", path)
            return None
        except (httpx.ConnectError, httpx.HTTPError):
            logger.warning("GET %s failed with network error", path)
            return None
        except ValueError:
            logger.error("GET %s returned non-JSON response", path)
            return None

    async def _post(
        self,
        path: str,
        json: dict | None = None,
        expected_status: int = 200,
        timeout: float | None = None,
    ) -> dict | None:
        try:
            response = await self._http.post(path, json=json or {}, timeout=timeout)
            if response.status_code != expected_status:
                logger.warning("POST %s returned %d", path, response.status_code)
                self._stop_when_not_allowed(response)
                return None
            return response.json()
        except httpx.TimeoutException:
            logger.warning("POST %s timed out", path)
            return None
        except (httpx.ConnectError, httpx.HTTPError):
            logger.warning("POST %s failed with network error", path)
            return None
        except ValueError:
            logger.error("POST %s returned non-JSON response", path)
            return None

    async def _post_or_error(
        self,
        path: str,
        json: dict | None = None,
        expected_status: int = 200,
        timeout: float | None = None,
    ) -> dict | GatewayError | None:
        call = self._http.post(path, json=json or {}, timeout=timeout)
        return await self._keep_refusal("POST", path, call, expected_status)

    async def _get_or_error(
        self, path: str, timeout: float | None = None
    ) -> dict | GatewayError | None:
        return await self._keep_refusal("GET", path, self._http.get(path, timeout=timeout))

    async def _put_or_error(
        self, path: str, json: dict | None = None, content: bytes | None = None
    ) -> dict | GatewayError | None:
        """With ``content`` the body is a file, else JSON."""
        body: dict[str, Any] = {"json": json or {}} if content is None else {"content": content}
        call = self._http.put(path, **body, timeout=_CHANGE_TIMEOUT_SECONDS)
        return await self._keep_refusal("PUT", path, call)

    async def _delete_or_error(
        self, path: str, expected_status: int = httpx.codes.OK, timeout: float | None = None
    ) -> dict | GatewayError | None:
        call = self._http.delete(path, timeout=timeout or _CHANGE_TIMEOUT_SECONDS)
        return await self._keep_refusal("DELETE", path, call, expected_status)

    async def _image(self, path: str) -> tuple[bytes, str] | None:
        """The image and its content type; None when there is none."""
        try:
            response = await self._http.get(path)
        except httpx.HTTPError:
            logger.warning("GET %s failed with network error", path)
            return None
        if response.status_code != httpx.codes.OK:
            return None
        return response.content, response.headers.get("Content-Type", "")

    async def _keep_refusal(
        self,
        method: str,
        path: str,
        call: Awaitable[httpx.Response],
        expected_status: int = httpx.codes.OK,
    ) -> dict | GatewayError | None:
        """A call that keeps a refusal: a non-expected status whose body is
        the error envelope comes back as ``GatewayError``. Transport failure,
        non-JSON and an envelope that does not parse are still ``None``."""
        try:
            response = await call
            body = {} if response.status_code == httpx.codes.NO_CONTENT else response.json()
        except httpx.TimeoutException:
            logger.warning("%s %s timed out", method, path)
            return None
        except (httpx.ConnectError, httpx.HTTPError):
            logger.warning("%s %s failed with network error", method, path)
            return None
        except ValueError:
            logger.error("%s %s returned non-JSON response", method, path)
            return None
        if response.status_code == expected_status:
            return body
        logger.warning("%s %s returned %d", method, path, response.status_code)
        return self._parse_error(response.status_code, body)

    @staticmethod
    def _parse_error(status_code: int, body: object) -> GatewayError | None:
        if not isinstance(body, dict):
            return None
        try:
            return GatewayError.model_validate({**body, "status_code": status_code})
        except ValidationError:
            return None

    async def _put(self, path: str, json: dict | None = None) -> dict | None:
        try:
            response = await self._http.put(path, json=json or {})
            if response.status_code != httpx.codes.OK:
                logger.warning("PUT %s returned %d", path, response.status_code)
                self._stop_when_not_allowed(response)
                return None
            return response.json()
        except httpx.TimeoutException:
            logger.warning("PUT %s timed out", path)
            return None
        except (httpx.ConnectError, httpx.HTTPError):
            logger.warning("PUT %s failed with network error", path)
            return None
        except ValueError:
            logger.error("PUT %s returned non-JSON response", path)
            return None

    async def _delete(self, path: str, timeout: float | None = None) -> dict | None:
        try:
            response = await self._http.delete(path, timeout=timeout)
            if response.status_code != httpx.codes.OK:
                logger.warning("DELETE %s returned %d", path, response.status_code)
                self._stop_when_not_allowed(response)
                return None
            return response.json()
        except httpx.TimeoutException:
            logger.warning("DELETE %s timed out", path)
            return None
        except (httpx.ConnectError, httpx.HTTPError):
            logger.warning("DELETE %s failed with network error", path)
            return None
        except ValueError:
            logger.error("DELETE %s returned non-JSON response", path)
            return None

    async def _post_no_content(self, path: str) -> bool:
        """POST without a body that expects 204; True on success."""
        try:
            response = await self._http.post(path)
        except httpx.TimeoutException:
            logger.warning("POST %s timed out", path)
            return False
        except (httpx.ConnectError, httpx.HTTPError):
            logger.warning("POST %s failed with network error", path)
            return False
        if response.status_code != httpx.codes.NO_CONTENT:
            logger.warning("POST %s returned %d", path, response.status_code)
            self._stop_when_not_allowed(response)
            return False
        return True

    async def _put_no_content(self, path: str) -> bool:
        """PUT without a body that answers 204; True on success."""
        try:
            response = await self._http.put(path)
        except httpx.HTTPError:
            logger.warning("PUT %s failed with network error", path)
            return False
        if response.status_code != httpx.codes.NO_CONTENT:
            logger.warning("PUT %s returned %d", path, response.status_code)
            self._stop_when_not_allowed(response)
            return False
        return True

    async def _delete_no_content(self, path: str) -> bool:
        """DELETE that answers 204; True on success."""
        try:
            response = await self._http.delete(path)
        except httpx.HTTPError:
            logger.warning("DELETE %s failed with network error", path)
            return False
        if response.status_code != httpx.codes.NO_CONTENT:
            logger.warning("DELETE %s returned %d", path, response.status_code)
            self._stop_when_not_allowed(response)
            return False
        return True

    @classmethod
    def _stop_when_not_allowed(cls, response: httpx.Response) -> None:
        if response.status_code != httpx.codes.FORBIDDEN:
            return
        refusal = cls._parse_error(response.status_code, response.json())
        if refusal is not None and refusal.code in _NOT_ALLOWED_CODES:
            raise NotAllowedError(refusal.detail)

    @staticmethod
    def _parse(model: type[ModelT], data: dict | None) -> ModelT | None:
        if data is None:
            return None
        try:
            return model.model_validate(data)
        except ValidationError as exc:
            # Never the values: an answer can hold somebody's session.
            wrong = [(error["loc"], error["type"]) for error in exc.errors(include_input=False)]
            logger.error("Failed to parse %s: %s", model.__name__, wrong)
            return None
        except TypeError:
            logger.error("Failed to parse %s: not an object", model.__name__)
            return None

    async def close(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_) -> None:
        await self.close()
