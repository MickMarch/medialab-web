from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from medialab_web._version import version
from medialab_web.constants import MANIFEST_MEDIA_TYPE, MANIFEST_PATH
from medialab_web.rendering import static_url

router = APIRouter()

# The colour behind the icon while the page opens from a home screen.
_SPLASH_COLOUR = "#111113"
_ICONS = (
    ("icons/icon-192.png", "192x192", "any"),
    ("icons/icon-512.png", "512x512", "any"),
    ("icons/icon-maskable-512.png", "512x512", "maskable"),
)


@router.get("/health", include_in_schema=False)
async def health() -> dict[str, str]:
    return {"status": "online", "version": version}


@router.get(MANIFEST_PATH, include_in_schema=False)
async def manifest(request: Request) -> JSONResponse:
    """The name and icons a phone uses for its home screen. Public: browsers
    fetch it without the session cookie."""
    name = request.app.state.config.app_name
    content: dict[str, Any] = {
        "name": name,
        "short_name": name,
        "start_url": "/",
        "display": "standalone",
        "background_color": _SPLASH_COLOUR,
        "theme_color": _SPLASH_COLOUR,
        "icons": [
            {"src": static_url(path), "sizes": sizes, "type": "image/png", "purpose": purpose}
            for path, sizes, purpose in _ICONS
        ],
    }
    return JSONResponse(content, media_type=MANIFEST_MEDIA_TYPE)
