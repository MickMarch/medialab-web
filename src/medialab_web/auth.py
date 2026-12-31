"""Who looks at the page: somebody who signed in with their Jellyfin account, or
whoever has the emergency key. A signed cookie remembers them."""

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from itsdangerous import BadSignature, SignatureExpired, TimestampSigner
from medialab_contracts import EMERGENCY_CALLER, AccessCode, AddedBy, Caller, Role

from medialab_web.config import AppConfig
from medialab_web.constants import (
    CALLER_FRESH_SECONDS,
    CALLERS_MAX,
    EMERGENCY_SESSION_PREFIX,
    LOGIN_PATH,
    PERSON_SESSION_PREFIX,
    SESSION_COOKIE_NAME,
)
from medialab_web.schemas.errors import GatewayError


class ConfigError(RuntimeError):
    """Raised at startup when a required secret is missing."""


def check_startup_config(cfg: AppConfig) -> None:
    if not cfg.web_password:
        raise ConfigError("WEB_PASSWORD is not set; nobody could let the first person in.")
    if not cfg.web_secret_key:
        raise ConfigError("WEB_SECRET_KEY is not set; sessions cannot be signed.")


def is_emergency_key(cfg: AppConfig, candidate: str) -> bool:
    return bool(cfg.web_password) and secrets.compare_digest(
        candidate.encode(), (cfg.web_password or "").encode()
    )


# --- the cookie ---


def _signer(cfg: AppConfig) -> TimestampSigner:
    return TimestampSigner(cfg.web_secret_key or "")


def _emergency_mark(cfg: AppConfig) -> str:
    """Changes with the key, so that another one signs out whoever had the old one."""
    secret, key = (cfg.web_secret_key or "").encode(), (cfg.web_password or "").encode()
    return hmac.new(secret, key, hashlib.sha256).hexdigest()


def issue_session(cfg: AppConfig, who: str) -> str:
    """The cookie of ``who``: a session from the gateway, or ``EMERGENCY_CALLER``."""
    if who == EMERGENCY_CALLER:
        value = EMERGENCY_SESSION_PREFIX + _emergency_mark(cfg)
    else:
        value = PERSON_SESSION_PREFIX + who
    return _signer(cfg).sign(value).decode()


def read_session(cfg: AppConfig, token: str | None) -> str | None:
    """Whose cookie it is; ``None`` for one that is missing, changed or too old."""
    if not token or not cfg.web_secret_key:
        return None
    try:
        value = _signer(cfg).unsign(token, max_age=cfg.session_max_age_seconds).decode()
    except (BadSignature, SignatureExpired, UnicodeError):
        return None
    if value.startswith(PERSON_SESSION_PREFIX):
        return value.removeprefix(PERSON_SESSION_PREFIX) or None
    is_emergency = secrets.compare_digest(value, EMERGENCY_SESSION_PREFIX + _emergency_mark(cfg))
    return EMERGENCY_CALLER if is_emergency else None


# --- who it is ---


@dataclass(frozen=True)
class Visitor:
    session: str
    """What the gateway is told with every call."""
    caller: Caller

    @property
    def is_admin(self) -> bool:
        """Only for what the page shows; the gateway decides."""
        return self.caller.role is Role.ADMIN

    def added(self, added_by: AddedBy | None) -> bool:
        person = self.caller.person
        return person is not None and added_by is not None and added_by.id == person.id

    def may_change(self, added_by: AddedBy | None) -> bool:
        return self.is_admin or self.added(added_by)


class Callers:
    """What the gateway said about each session, for a few seconds. While it does
    not answer, its last word counts."""

    def __init__(self) -> None:
        self._known: dict[str, tuple[float, Caller]] = {}

    def fresh(self, session: str) -> Caller | None:
        at, caller = self._known.get(session, (0.0, None))
        return caller if time.monotonic() - at < CALLER_FRESH_SECONDS else None

    def last(self, session: str) -> Caller | None:
        known = self._known.get(session)
        return known[1] if known else None

    def remember(self, session: str, caller: Caller) -> None:
        self._known.pop(session, None)
        while len(self._known) >= CALLERS_MAX:
            del self._known[next(iter(self._known))]
        self._known[session] = (time.monotonic(), caller)

    def forget(self, session: str) -> None:
        self._known.pop(session, None)


class LoginRequired(HTTPException):
    """Turned into a redirect to the login page by the app's handler."""

    def __init__(self) -> None:
        super().__init__(status_code=status.HTTP_303_SEE_OTHER, headers={"Location": LOGIN_PATH})
        self.location = LOGIN_PATH


class AdminRequired(HTTPException):
    """Turned into a page or a dialog that says so by the app's handler."""

    def __init__(self) -> None:
        super().__init__(status_code=status.HTTP_403_FORBIDDEN)


class GatewayAway(HTTPException):
    """Nobody can say who this is right now. Turned into a page or a dialog."""

    def __init__(self) -> None:
        super().__init__(status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


async def _caller(request: Request, session: str) -> Caller:
    if session == EMERGENCY_CALLER:
        return Caller(role=Role.ADMIN)
    callers: Callers = request.app.state.callers
    if known := callers.fresh(session):
        return known
    answer = await request.app.state.client.for_person(session).who_am_i()
    if isinstance(answer, Caller):
        callers.remember(session, answer)
        return answer
    if isinstance(answer, GatewayError) and answer.code == AccessCode.SIGNED_OUT.value:
        callers.forget(session)
        raise LoginRequired()
    if last := callers.last(session):
        return last
    raise GatewayAway()


async def require_session(request: Request) -> Visitor:
    session = read_session(request.app.state.config, request.cookies.get(SESSION_COOKIE_NAME))
    if session is None:
        raise LoginRequired()
    visitor = Visitor(session, await _caller(request, session))
    request.state.visitor = visitor
    return visitor


def visitor_of(request: Request) -> Visitor:
    """Whoever ``require_session`` found."""
    return request.state.visitor


async def require_admin(visitor: Annotated[Visitor, Depends(require_session)]) -> Visitor:
    if not visitor.is_admin:
        raise AdminRequired()
    return visitor
