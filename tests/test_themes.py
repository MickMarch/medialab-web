"""Themes: complete palettes, readable pairs, and the per-browser choice."""

import re
from math import dist

import pytest

from medialab_web.constants import (
    APPEARANCE_PATH,
    AVATAR_COLOURS,
    DEFAULT_THEME,
    SESSION_COOKIE_NAME,
    THEME_COOKIE,
    THEME_LABELS,
    THEME_MODE_COOKIE,
    THEME_MODE_LABELS,
    Theme,
    ThemeMode,
)
from medialab_web.rendering import (
    STATIC_DIR,
    STYLESHEET_NAME,
    TEMPLATES_DIR,
    THEMES_STYLESHEET_NAME,
)

MIN_CONTRAST = 4.5
MIN_SHAPE_CONTRAST = 3.0
MIN_COLOUR_DISTANCE = 0.08
"""In OKLab, where equal steps look equally big."""
TEXT_PAIRS = [
    ("fg", "bg"),
    ("fg", "card"),
    ("fg", "line"),
    ("muted", "bg"),
    ("muted", "card"),
    ("accent", "bg"),
    ("accent", "card"),
    ("on-fill", "fill"),
    ("on-selected", "selected"),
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


@pytest.mark.parametrize("theme", list(Theme))
def test_what_is_selected_stands_out_and_is_not_the_button_colour(theme: Theme) -> None:
    palette = _palette(theme)
    for side in (0, 1):
        selected = palette["selected"][side]
        assert selected not in (palette["fill"][side], palette["accent"][side])
        assert _contrast(selected, palette["bg"][side]) >= MIN_SHAPE_CONTRAST
        assert _contrast(selected, palette["card"][side]) >= MIN_SHAPE_CONTRAST


def _oklab(colour: str) -> tuple[float, ...]:
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    long = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    medium = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    short = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (
        0.2104542553 * long + 0.7936177850 * medium - 0.0040720468 * short,
        1.9779984951 * long - 2.4285922050 * medium + 0.4505937099 * short,
        0.0259040371 * long + 0.7827717662 * medium - 0.8086757660 * short,
    )


@pytest.mark.parametrize("theme", list(Theme))
@pytest.mark.parametrize(
    "pair", [("bad", "fill"), ("bad", "selected"), ("bad", "warn"), ("selected", "warn")]
)
def test_colours_with_a_meaning_differ(theme: Theme, pair: tuple[str, str]) -> None:
    palette = _palette(theme)
    for side in (0, 1):
        one, other = (_oklab(palette[name][side]) for name in pair)
        assert dist(one, other) >= MIN_COLOUR_DISTANCE, side


def test_the_colourful_themes_come_first() -> None:
    assert list(THEME_LABELS) == list(Theme)
    assert list(Theme).index(DEFAULT_THEME) == list(Theme).index(Theme.CHERRY) + 1


def test_layout_names_no_colour_itself() -> None:
    assert re.findall(r"#[0-9a-fA-F]{3,8}\b(?=[;, )])|(?:rgb|hsl)a?\(", _LAYOUT_CSS) == []
    text_colours = set(re.findall(r"[\s{;]color: ([^;}]+)", _LAYOUT_CSS))
    assert all(colour == "inherit" or colour.startswith("var(") for colour in text_colours)


def test_layout_and_palettes_name_the_same_variables() -> None:
    used = set(re.findall(r"var\(--([\w-]+)", _LAYOUT_CSS))
    markup = "".join(page.read_text(encoding="utf-8") for page in TEMPLATES_DIR.rglob("*.html"))
    own = set(re.findall(r"--([\w-]+):", _LAYOUT_CSS + markup))
    assert used - own == VARIABLES


def test_fallback_is_the_default_theme_in_the_dark() -> None:
    block = re.search(r":root \{\n(.*?)\}", _THEMES_CSS, re.S)
    assert block is not None
    fallback = dict(re.findall(r"--([\w-]+): (#\w{6});", block.group(1)))
    assert fallback == {name: dark for name, (_, dark) in _palette(DEFAULT_THEME).items()}


def test_a_letter_reads_well_on_every_avatar_colour() -> None:
    rules = re.findall(r"\.avatar-(\d) \{ background: (#\w{6}); color: (#\w{6}); \}", _THEMES_CSS)
    assert [int(number) for number, _, _ in rules] == list(range(AVATAR_COLOURS))
    assert all(_contrast(back, text) >= MIN_CONTRAST for _, back, text in rules)


def test_plain_badge_sets_its_own_text_colour() -> None:
    badge = re.search(r"^\.badge \{(.*?)\}", _LAYOUT_CSS, re.M)
    assert badge is not None and " color: var(--fg)" in badge.group(1)


def test_every_choice_has_a_label() -> None:
    assert set(THEME_LABELS) == set(Theme)
    assert set(THEME_MODE_LABELS) == set(ThemeMode)


async def test_default_follows_the_device(client) -> None:
    page = (await client.get("/login")).text
    assert 'data-theme="slate" data-mode="system"' in page


async def test_choice_is_kept_and_shown(logged_in) -> None:
    response = await logged_in.post(APPEARANCE_PATH, data={"theme": "gruvbox", "mode": "dark"})
    assert response.status_code == 303
    page = (await logged_in.get("/profile")).text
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
