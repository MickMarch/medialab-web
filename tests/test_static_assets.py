"""The stylesheet link changes with the file, so a browser never reuses an old copy."""

import re
from pathlib import Path

import httpx
import pytest

from medialab_web import rendering


def test_url_changes_with_content(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rendering, "STATIC_DIR", tmp_path)
    sheet = tmp_path / "app.css"
    sheet.write_text("a {}", encoding="utf-8")
    first = rendering.static_url("app.css")
    assert first == rendering.static_url("app.css")
    sheet.write_text("b {}", encoding="utf-8")
    assert rendering.static_url("app.css") != first


async def test_page_links_the_versioned_stylesheet(client: httpx.AsyncClient) -> None:
    page = await client.get("/login")
    link = re.search(r'href="(/static/app\.css\?v=[0-9a-f]+)"', page.text)
    assert link is not None
    assert (await client.get(link.group(1))).status_code == httpx.codes.OK
