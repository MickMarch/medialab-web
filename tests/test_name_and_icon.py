import httpx
import pytest

from medialab_web.config import AppConfig
from medialab_web.constants import DEFAULT_APP_NAME, MANIFEST_MEDIA_TYPE, MANIFEST_PATH
from medialab_web.main import create_app
from tests.conftest import PASSWORD, SECRET

CHOSEN_NAME = "Mick's Medialab"
ESCAPED_NAME = "Mick&#39;s Medialab"


@pytest.fixture
async def visitor():
    """Someone who has not signed in, on an app with a chosen name."""
    credentials = {"web_password": PASSWORD, "web_secret_key": SECRET}
    app = create_app(AppConfig(_env_file=None, app_name=CHOSEN_NAME, **credentials))
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


def test_the_name_has_a_neutral_default():
    assert AppConfig(_env_file=None).app_name == DEFAULT_APP_NAME


@pytest.mark.parametrize("blank", ["", "   "])
def test_a_blank_name_is_the_default(blank):
    assert AppConfig(_env_file=None, app_name=blank).app_name == DEFAULT_APP_NAME


def test_a_double_quoted_name_keeps_its_apostrophe(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(f'APP_NAME="{CHOSEN_NAME}"\n', encoding="utf-8")
    assert AppConfig(_env_file=env_file).app_name == CHOSEN_NAME


async def test_the_chosen_name_is_the_title_and_the_brand(visitor):
    text = (await visitor.get("/login")).text
    assert f"<title>Sign in - {ESCAPED_NAME}</title>" in text
    assert f">{ESCAPED_NAME}</a>" in text


async def test_manifest_names_the_app_and_every_icon_loads_signed_out(visitor):
    response = await visitor.get(MANIFEST_PATH)
    assert response.headers["content-type"].startswith(MANIFEST_MEDIA_TYPE)
    manifest = response.json()
    assert manifest["name"] == CHOSEN_NAME
    assert {icon["purpose"] for icon in manifest["icons"]} == {"any", "maskable"}
    for icon in manifest["icons"]:
        loaded = await visitor.get(icon["src"])
        assert loaded.status_code == httpx.codes.OK
        assert loaded.headers["content-type"] == icon["type"]


async def test_pages_link_the_tab_and_home_screen_icons(logged_in):
    text = (await logged_in.get("/search")).text
    assert f"<title>Search - {DEFAULT_APP_NAME}</title>" in text
    for rel in ("icon", "apple-touch-icon", "manifest"):
        assert f'<link rel="{rel}"' in text
