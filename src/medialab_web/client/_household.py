import httpx
from medialab_contracts import (
    API_PREFIX,
    ApproveRequest,
    Caller,
    HouseholdPerson,
    HouseholdResponse,
    PersonUpdate,
    Role,
    SignInRequest,
    SignInResult,
)

from medialab_web.client._base import _BaseClient
from medialab_web.schemas.errors import GatewayError

_HOUSEHOLD_PATH = f"{API_PREFIX}/household"
# On every page, which waits for it.
_WHO_TIMEOUT_SECONDS = 5.0
_SIGN_IN_TIMEOUT_SECONDS = 30.0


class _HouseholdMixin(_BaseClient):
    async def sign_in(self, request: SignInRequest) -> SignInResult | GatewayError | None:
        data = await self._post_or_error(
            f"{_HOUSEHOLD_PATH}/sign-in",
            json=request.model_dump(mode="json"),
            timeout=_SIGN_IN_TIMEOUT_SECONDS,
        )
        return data if isinstance(data, GatewayError) else self._parse(SignInResult, data)

    async def who_am_i(self) -> Caller | GatewayError | None:
        data = await self._get_or_error(f"{_HOUSEHOLD_PATH}/me", timeout=_WHO_TIMEOUT_SECONDS)
        return data if isinstance(data, GatewayError) else self._parse(Caller, data)

    async def household(self) -> HouseholdResponse | None:
        return self._parse(HouseholdResponse, await self._get(_HOUSEHOLD_PATH))

    async def approve_person(
        self, person_id: str, role: Role
    ) -> HouseholdPerson | GatewayError | None:
        body = ApproveRequest(role=role).model_dump(mode="json")
        data = await self._post_or_error(f"{_HOUSEHOLD_PATH}/{person_id}/approve", json=body)
        return self._person(data)

    async def update_person(
        self, person_id: str, change: PersonUpdate
    ) -> HouseholdPerson | GatewayError | None:
        body = change.model_dump(mode="json", exclude_none=True)
        return self._person(await self._put_or_error(f"{_HOUSEHOLD_PATH}/{person_id}", json=body))

    async def remove_person(self, person_id: str) -> bool | GatewayError:
        """Refuse or remove; ``False`` when the gateway did not answer."""
        data = await self._delete_or_error(
            f"{_HOUSEHOLD_PATH}/{person_id}", expected_status=httpx.codes.NO_CONTENT
        )
        return data if isinstance(data, GatewayError) else data is not None

    async def person_picture(self, person_id: str) -> tuple[bytes, str] | None:
        """The image and its content type; None when there is none."""
        return await self._image(self._picture_path(person_id))

    async def save_picture(
        self, person_id: str, picture: bytes
    ) -> HouseholdPerson | GatewayError | None:
        return self._person(
            await self._put_or_error(self._picture_path(person_id), content=picture)
        )

    async def remove_picture(self, person_id: str) -> HouseholdPerson | GatewayError | None:
        return self._person(await self._delete_or_error(self._picture_path(person_id)))

    async def sign_out_everywhere(self, person_id: str) -> bool:
        """Every browser this person signed in with has to sign in again."""
        return await self._post_no_content(f"{_HOUSEHOLD_PATH}/{person_id}/sign-out")

    @staticmethod
    def _picture_path(person_id: str) -> str:
        return f"{_HOUSEHOLD_PATH}/{person_id}/picture"

    def _person(self, data: dict | GatewayError | None) -> HouseholdPerson | GatewayError | None:
        return data if isinstance(data, GatewayError) else self._parse(HouseholdPerson, data)
