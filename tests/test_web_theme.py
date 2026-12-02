"""Thème de la maquette v5 (ticket 14, seam 7) : jetons de `index.css`, contraste, tiroir plein écran."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CSS = ROOT / "web" / "src" / "styles" / "index.css"
MAQUETTE = ROOT / "prototype" / "interface" / "maquette-v5.html"

COLORS = [
    "bg", "panel", "raised", "line", "line-2", "ink", "muted", "faint",
    "accent", "accent-soft", "ok", "ok-soft", "warn", "warn-soft",
    "bad", "bad-soft", "agent", "agent-soft",
]  # fmt: skip
SURFACES = ["bg", "panel", "raised"]
TEXT_INKS = ["ink", "muted", "accent", "ok", "warn", "bad", "agent"]

DECLARATION = re.compile(r"(--[\w-]+)\s*:\s*([^;}]+);")


def _normalise(value: str) -> str:
    return re.sub(r"(?<!\d)0\.", ".", re.sub(r"\s+", "", value.strip().lower()))


def _declarations(text: str) -> dict[str, str]:
    return {name: value.strip() for name, value in DECLARATION.findall(text)}


def _theme_block(css: str) -> str:
    start = css.find("@theme")
    assert start != -1, "index.css n'a pas de bloc @theme"
    open_at = css.index("{", start)
    depth = 0
    for index in range(open_at, len(css)):
        depth += {"{": 1, "}": -1}.get(css[index], 0)
        if depth == 0:
            return css[open_at + 1 : index]
    raise AssertionError("bloc @theme non fermé")


def _resolve(value: str, declared: dict[str, str]) -> str:
    match = re.fullmatch(r"var\((--[\w-]+)\)", value.strip())
    if match is None:
        return value.strip()
    name = match.group(1)
    assert name in declared, f"{name} n'est pas déclaré"
    return _resolve(declared[name], declared)


def _theme_color(name: str) -> str:
    """Valeur de `--color-<name>` exposée par `@theme`, après résolution des `var()`."""
    css = CSS.read_text()
    exposed = _declarations(_theme_block(css))
    assert f"--color-{name}" in exposed, f"--color-{name} absent de @theme"
    return _resolve(exposed[f"--color-{name}"], _declarations(css))


def _maquette_tokens() -> dict[str, str]:
    root = re.search(r":root\s*\{(.*?)\}", MAQUETTE.read_text(), re.S)
    assert root is not None, "maquette sans :root"
    return _declarations(root.group(1))


def _luminance(hex_color: str) -> float:
    assert re.fullmatch(r"#[0-9a-fA-F]{6}", hex_color), f"couleur opaque attendue : {hex_color}"
    channels = [int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(first: str, second: str) -> float:
    high, low = sorted([_luminance(first), _luminance(second)], reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.factory_green_ok(
    reason="la maquette existe déjà : caractérise la source des valeurs attendues"
)
def test_the_maquette_declares_every_token_the_ticket_names() -> None:
    tokens = _maquette_tokens()
    for name in [*COLORS, "radius"]:
        assert f"--{name}" in tokens, f"--{name} absent de la maquette"


@pytest.mark.parametrize("name", COLORS)
def test_index_css_exposes_each_maquette_color_to_tailwind_with_its_value(name: str) -> None:
    expected = _maquette_tokens()[f"--{name}"]

    assert _normalise(_theme_color(name)) == _normalise(expected)


def test_index_css_declares_the_maquette_radius() -> None:
    css = CSS.read_text()
    declared = _declarations(css)

    assert "--radius" in declared, "--radius absent de index.css"
    assert _normalise(declared["--radius"]) == _normalise(_maquette_tokens()["--radius"])


def test_index_css_paints_the_page_with_the_background_and_ink_tokens() -> None:
    css = CSS.read_text()
    body = re.search(r"(?:html\s*,\s*)?body\s*\{([^}]*)\}", css)

    assert body is not None, "pas de règle body"
    assert "#0a0a0a" not in css and "#fafafa" not in css, "couleurs du socle encore en dur"
    assert re.search(r"var\(--(color-)?bg\)", body.group(1)), body.group(1)
    assert re.search(r"var\(--(color-)?ink\)", body.group(1)), body.group(1)


@pytest.mark.parametrize("ink", TEXT_INKS)
@pytest.mark.parametrize("surface", SURFACES)
def test_each_ink_reaches_4_5_to_1_on_each_surface(ink: str, surface: str) -> None:
    ratio = _contrast(_theme_color(ink), _theme_color(surface))

    assert ratio >= 4.5, f"--{ink} sur --{surface} : {ratio:.2f}:1"


@pytest.mark.parametrize("surface", SURFACES)
def test_the_focus_outline_reaches_3_to_1_on_each_surface(surface: str) -> None:
    css = CSS.read_text()
    rule = re.search(r"[^{}]*:focus-visible[^{}]*\{([^}]*)\}", css)
    assert rule is not None, "pas de règle :focus-visible (critère 32)"
    outline = re.search(
        r"outline(?:-color)?\s*:[^;]*?(#[0-9a-fA-F]{6}|var\(--[\w-]+\))\s*(?:;|$)", rule.group(1)
    )
    assert outline is not None, rule.group(1)
    color = outline.group(1)
    if color.startswith("var("):
        name = color[len("var(--") : -1]
        color = _theme_color(name.removeprefix("color-"))

    ratio = _contrast(color, _theme_color(surface))
    assert ratio >= 3.0, f"focus sur --{surface} : {ratio:.2f}:1"


def test_the_full_screen_rule_under_900px_targets_the_drawer_class_not_every_dialog() -> None:
    css = CSS.read_text()
    rules = re.findall(r"([^{}]+)\{[^{}]*100dvh[^{}]*\}", css)

    assert rules, "aucune règle plein écran (100dvh)"
    for selector in rules:
        assert "role" not in selector, f"sélecteur trop large : {selector.strip()}"
        assert re.search(r"\.[\w-]+", selector), f"classe propre attendue : {selector.strip()}"
