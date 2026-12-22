"""Themes: complete palettes, readable pairs, and the per-browser choice."""

import re

import pytest

from medialab_web.constants import (
    APPEARANCE_PATH,
    SESSION_COOKIE_NAME,
    THEME_COOKIE,
    THEME_LABELS,
    THEME_MODE_COOKIE,
    THEME_MODE_LABELS,
    Theme,
    ThemeMode,
)
from medialab_web.rendering import STATIC_DIR, STYLESHEET_NAME, THEMES_STYLESHEET_NAME

MIN_CONTRAST = 4.5
TEXT_PAIRS = [
    ("fg", "bg"),
    ("fg", "card"),
    ("fg", "line"),
    ("muted", "bg"),
    ("muted", "card"),
    ("accent", "bg"),
    ("accent", "card"),
    ("on-fill", "fill"),
    ("on-ok", "ok"),
    ("on-warn", "warn"),
    ("on-bad", "bad"),
]
VARIABLES = {name for pair in TEXT_PAIRS for name in pair}

_THEMES_CSS = (STATIC_DIR / THEMES_STYLESHEET_NAME).read_text(encoding="utf-8")
_LAYOUT_CSS = (STATIC_DIR / STYLESHEET_NAME).read_text(encoding="utf-8")


def _palette(theme: Theme) -> dict[str, tuple[str, str]]:
    block = re.search(rf'\[data-theme="{theme.value}"\] {{(.*?)}}', _THEMES_CSS, re.S)
    assert block is not None
    pairs = re.findall(r"--([\w-]+): light-dark\((#\w{6}), (#\w{6})\);", block.group(1))
    return {name: (light, dark) for name, light, dark in pairs}


def _luminance(colour: str) -> float:
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(one: str, other: str) -> float:
    low, high = sorted((_luminance(one), _luminance(other)))
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("theme", list(Theme))
def test_palette_is_complete_and_readable(theme: Theme) -> None:
    palette = _palette(theme)
    assert set(palette) == VARIABLES
    for side in (0, 1):
        for text, surface in TEXT_PAIRS:
            ratio = _contrast(palette[text][side], palette[surface][side])
            assert ratio >= MIN_CONTRAST, f"{text} on {surface}, side {side}: {ratio:.2f}"


def test_layout_names_no_colour_itself() -> None:
    assert re.findall(r"#[0-9a-fA-F]{3,8}\b(?=[;, )])|rgba?\(", _LAYOUT_CSS) == []


def test_layout_uses_only_defined_colours() -> None:
    assert VARIABLES - set(re.findall(r"var\(--([\w-]+)", _LAYOUT_CSS)) == set()


def test_every_choice_has_a_label() -> None:
    assert set(THEME_LABELS) == set(Theme)
    assert set(THEME_MODE_LABELS) == set(ThemeMode)


async def test_default_follows_the_device(client) -> None:
    page = (await client.get("/login")).text
    assert 'data-theme="slate" data-mode="system"' in page


async def test_choice_is_kept_and_shown(logged_in) -> None:
    response = await logged_in.post(APPEARANCE_PATH, data={"theme": "gruvbox", "mode": "dark"})
    assert response.status_code == 303
    page = (await logged_in.get("/settings")).text
    assert 'data-theme="gruvbox" data-mode="dark"' in page
    assert '<option value="gruvbox" selected>' in page
    assert '<option value="dark" selected>' in page


async def test_unknown_cookie_falls_back(client) -> None:
    client.cookies.set(THEME_COOKIE, "neon")
    client.cookies.set(THEME_MODE_COOKIE, '"><script>')
    page = (await client.get("/login")).text
    assert 'data-theme="slate" data-mode="system"' in page


async def test_unknown_choice_is_refused(logged_in) -> None:
    response = await logged_in.post(APPEARANCE_PATH, data={"theme": "neon", "mode": "dark"})
    assert response.status_code == 422


async def test_saving_needs_a_session(client) -> None:
    assert SESSION_COOKIE_NAME not in client.cookies
    response = await client.post(APPEARANCE_PATH, data={"theme": "slate", "mode": "dark"})
    assert response.headers["location"] == "/login"
