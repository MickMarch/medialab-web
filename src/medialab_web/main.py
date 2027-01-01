import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, Request, Response, status
from fastapi.responses import PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from medialab_web.auth import (
    AdminRequired,
    Callers,
    GatewayAway,
    LoginRequired,
    check_startup_config,
)
from medialab_web.client import OrchestratorClient
from medialab_web.config import AppConfig, config
from medialab_web.constants import (
    ADMIN_ONLY_MESSAGE,
    ADMIN_ONLY_TITLE,
    EMERGENCY_LOGIN_PATH,
    FOREIGN_FORM_MESSAGE,
    GATEWAY_AWAY_MESSAGE,
    GATEWAY_AWAY_TITLE,
    HX_REDIRECT_HEADER,
    HX_REQUEST_HEADER,
    NOT_ALLOWED_TITLE,
    SCOPE_NOT_A_NUMBER_MESSAGE,
    SESSION_COOKIE_NAME,
)
from medialab_web.limiter import limiter
from medialab_web.rendering import STATIC_DIR, STATIC_PATH, failure_dialog, render
from medialab_web.routes import (
    coming_up,
    discover,
    household,
    jobs,
    leftovers,
    library,
    messages,
    notifications,
    pages,
    people,
    profile,
    quick_add,
    search,
    settings,
    shows,
    system,
    tidy,
    trailers,
    watchlist,
)
from medialab_web.schemas.errors import NotAllowedError

logger = logging.getLogger(__name__)
_ONLY_LOOKING = frozenset({"GET", "HEAD", "OPTIONS"})


def _is_foreign(request: Request) -> bool:
    """Whether another website sent this. The cookie alone does not tell: a
    browser also sends it for another port of the same computer."""
    origin = request.headers.get("origin")
    if request.method in _ONLY_LOOKING or origin is None:
        return False
    return urlsplit(origin).netloc.lower() != request.headers.get("host", "").lower()


def create_app(cfg: AppConfig | None = None) -> FastAPI:
    cfg = cfg or config

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        check_startup_config(cfg)
        app.state.client = OrchestratorClient(
            base_url=cfg.orchestrator_url,
            api_key=cfg.orchestrator_api_key,
            torrent_search_timeout=cfg.gateway_timeout_seconds,
        )
        yield
        await app.state.client.close()

    app = FastAPI(title="medialab-web", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.config = cfg
    app.state.callers = Callers()
    app.state.limiter = limiter
    app.add_middleware(SlowAPIMiddleware)

    @app.middleware("http")
    async def _own_forms_only(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if _is_foreign(request):
            logger.warning("Refused a form of another website for %s", request.url.path)
            return PlainTextResponse(FOREIGN_FORM_MESSAGE, status.HTTP_403_FORBIDDEN)
        return await call_next(request)

    def _said(request: Request, title: str, message: str, status_code: int) -> Response:
        if HX_REQUEST_HEADER in request.headers:
            return failure_dialog(request, message, status_code, title)
        context = {"title": title, "message": message}
        return render(request, "refused.html", context, status_code=status_code)

    @app.exception_handler(LoginRequired)
    async def _redirect_to_login(request: Request, exc: LoginRequired) -> Response:
        if HX_REQUEST_HEADER in request.headers:
            # A plain redirect would put the login page inside a piece of this one.
            response = Response(headers={HX_REDIRECT_HEADER: exc.location})
        else:
            response = RedirectResponse(exc.location, status_code=exc.status_code)
        response.delete_cookie(SESSION_COOKIE_NAME)
        return response

    @app.exception_handler(AdminRequired)
    async def _admins_only(request: Request, exc: AdminRequired) -> Response:
        return _said(request, ADMIN_ONLY_TITLE, ADMIN_ONLY_MESSAGE, exc.status_code)

    @app.exception_handler(GatewayAway)
    async def _away(request: Request, exc: GatewayAway) -> Response:
        return _said(request, GATEWAY_AWAY_TITLE, GATEWAY_AWAY_MESSAGE, exc.status_code)

    @app.exception_handler(NotAllowedError)
    async def _not_allowed(request: Request, exc: NotAllowedError) -> Response:
        return _said(request, NOT_ALLOWED_TITLE, str(exc), status.HTTP_403_FORBIDDEN)

    @app.exception_handler(search.ScopeError)
    async def _not_a_number(request: Request, exc: search.ScopeError) -> Response:
        return failure_dialog(
            request, SCOPE_NOT_A_NUMBER_MESSAGE, status.HTTP_422_UNPROCESSABLE_CONTENT
        )

    @app.exception_handler(RateLimitExceeded)
    async def _too_many(request: Request, exc: RateLimitExceeded) -> Response:
        return render(
            request,
            "login.html",
            {
                "error": "Too many attempts; wait a minute.",
                "is_emergency": request.url.path == EMERGENCY_LOGIN_PATH,
            },
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    app.mount(STATIC_PATH, StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(system.router)
    app.include_router(pages.router)
    app.include_router(coming_up.router)
    app.include_router(jobs.router)
    app.include_router(quick_add.router)
    app.include_router(search.router)
    app.include_router(settings.router)
    app.include_router(household.router)
    app.include_router(profile.router)
    app.include_router(messages.router)
    app.include_router(notifications.router)
    app.include_router(discover.router)
    app.include_router(leftovers.router)
    app.include_router(tidy.router)
    app.include_router(library.router)
    app.include_router(shows.router)
    app.include_router(people.router)
    app.include_router(trailers.router)
    app.include_router(watchlist.router)
    return app


app = create_app()


def main() -> None:
    logging.basicConfig(level=config.log_level)
    uvicorn.run("medialab_web.main:app", host=config.api_host, port=config.api_port)


def dev() -> None:
    logging.basicConfig(level=config.log_level)
    uvicorn.run("medialab_web.main:app", host=config.api_host, port=config.api_port, reload=True)
