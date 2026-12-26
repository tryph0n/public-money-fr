"""The committed fonts keep the rules of their licence, and the build script checks its inputs."""

import dataclasses
import hashlib
import importlib.util
import re
import urllib.error
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest
from fontTools.ttLib import TTFont

from tests.site_support import EXPECTED_PATHS, read
from web.theme import FONT_TEXT, FONT_UI

ROOT = Path(__file__).resolve().parent.parent
FONTS_DIR = ROOT / "web" / "static" / "fonts"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "build_fonts", ROOT / "scripts" / "build_fonts.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


script = load_script()
FAMILIES = {family.name: family for family in script.FAMILIES}


def load(name: str) -> tuple[TTFont, int]:
    path = FONTS_DIR / FAMILIES[name].font_file
    return TTFont(path), path.stat().st_size


@pytest.mark.parametrize("name", ["PMF Serif", "PMF Sans"])
def test_committed_font_keeps_the_rules_of_the_licence(name: str) -> None:
    font, size = load(name)
    assert script.font_problems(font, size, FAMILIES[name]) == []


@pytest.mark.parametrize("name", ["PMF Serif", "PMF Sans"])
def test_committed_licence_file_is_the_pinned_one(name: str) -> None:
    family = FAMILIES[name]
    data = (FONTS_DIR / family.licence_file).read_bytes()
    script.check_sha256(family.licence_file, data, family.licence_sha256)


def set_advance(advance: int) -> Callable[[TTFont], None]:
    def damage(font: TTFont) -> None:
        glyph = font.getBestCmap()[0x202F]
        font["hmtx"][glyph] = (advance, 0)

    return damage


def set_name(name_id: int, value: str, platform: int) -> Callable[[TTFont], None]:
    encoding, language = (1, 0x409) if platform == 3 else (0, 0)
    return lambda font: font["name"].setName(value, name_id, platform, encoding, language)


def remove_record(name_id: int) -> Callable[[TTFont], None]:
    return lambda font: font["name"].removeNames(nameID=name_id)


def out_of_range(advance: int) -> list[str]:
    return [f"U+202F advance {advance} out of range at weight {w}" for w in (400, 600)]


@pytest.mark.parametrize(
    ("name", "damage", "problems"),
    [
        ("PMF Sans", set_name(1, "PMF Sans Bold", 3), ["name ID 1 is not PMF Sans"]),
        ("PMF Sans", set_name(1, "PMF Sans ExtraLight", 1), ["name ID 1 is not PMF Sans"]),
        ("PMF Sans", set_name(4, "PMF Sans ExtraLight", 3), ["name ID 4 is not PMF Sans"]),
        (
            "PMF Sans",
            set_name(6, "SourceSans3VF-Bold", 3),
            ["a record other than 0 and 7 holds Source"],
        ),
        ("PMF Sans", remove_record(13), ["record 13 is missing"]),
        ("PMF Sans", remove_record(14), ["record 14 is missing"]),
        ("PMF Sans", set_advance(159), out_of_range(159)),
        ("PMF Sans", set_advance(181), out_of_range(181)),
        ("PMF Serif", set_advance(119), out_of_range(119)),
        ("PMF Sans", set_advance(160), []),
        ("PMF Sans", set_advance(180), []),
        ("PMF Serif", set_advance(120), []),
    ],
    ids=[
        "wrong-name-id-1",
        "wrong-mac-name-id-1",
        "wrong-name-id-4",
        "source-in-a-record",
        "no-licence-text",
        "no-licence-url",
        "sans-advance-just-too-narrow",
        "sans-advance-just-too-wide",
        "serif-advance-just-too-narrow",
        "sans-advance-lowest-allowed",
        "sans-advance-highest-allowed",
        "serif-advance-lowest-allowed",
    ],
)
def test_font_check_reports_each_broken_rule_and_accepts_the_limits(
    name: str, damage: Callable[[TTFont], None], problems: list[str]
) -> None:
    font, size = load(name)
    damage(font)
    assert script.font_problems(font, size, FAMILIES[name]) == problems


def test_font_check_fails_on_a_file_above_60_kb() -> None:
    font, _ = load("PMF Sans")
    problems = script.font_problems(font, 60 * 1024 + 1, FAMILIES["PMF Sans"])
    assert problems == ["file above 60 KB"]


def test_build_stops_on_a_wrong_hash_of_the_last_input_before_it_builds_or_writes(
    tmp_path: Path,
) -> None:
    serif, sans = (
        dataclasses.replace(
            family,
            font_sha256=hashlib.sha256(b"font").hexdigest(),
            licence_sha256=hashlib.sha256(b"licence").hexdigest(),
        )
        for family in script.FAMILIES
    )
    sans = dataclasses.replace(sans, licence_sha256="0" * 64)
    bodies = {
        serif.font_url: b"font",
        serif.licence_url: b"licence",
        sans.font_url: b"font",
        sans.licence_url: b"licence",
    }
    out = tmp_path / "fonts"
    with pytest.raises(ValueError, match="source-sans/3.052R/LICENSE.md"):
        script.build(out, fetch=bodies.__getitem__, families=(serif, sans))
    assert not out.exists()


def test_download_error_names_the_file_that_did_not_download(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(url: str, timeout: int) -> None:
        raise urllib.error.URLError("HTTP Error 404")

    monkeypatch.setattr(script.urllib.request, "urlopen", refuse)
    with pytest.raises(ValueError, match="NO-SUCH-FILE.md"):
        script.download("https://example.invalid/NO-SUCH-FILE.md")


def characters_missing_from_the_fonts(folder: Path, path: str) -> set[str]:
    """Return the characters of the visible text and the title of a built page that a font lacks."""
    page = read(folder, path)
    shown = "".join(page.text) + page.title
    wanted = {char for char in shown if char not in "\n\r"}
    cmaps = [load(name)[0].getBestCmap() for name in FAMILIES]
    return {char for char in wanted if any(ord(char) not in cmap for cmap in cmaps)}


@pytest.mark.parametrize("path", EXPECTED_PATHS)
def test_both_fonts_cover_the_text_and_the_title_of_each_built_page(site: Path, path: str) -> None:
    assert characters_missing_from_the_fonts(site, path) == set()


def test_coverage_check_names_a_character_that_a_font_lacks(tmp_path: Path) -> None:
    (tmp_path / "page.html").write_text(
        "<html><head><title>Titre a\u2011b</title></head>"
        "<body><p>Un euro €,\nun oméga Ω et un œuf.</p>"
        "</body></html>",
        encoding="utf-8",
    )
    assert characters_missing_from_the_fonts(tmp_path, "page.html") == {"\u2011", "Ω"}


@pytest.mark.parametrize("path", EXPECTED_PATHS)
def test_page_preloads_both_fonts_and_its_footer_links_to_both_licences(
    site: Path, path: str
) -> None:
    page = read(site, path)
    preloads = {
        attrs["href"]: attrs for attrs in page.attrs_of("link") if attrs.get("rel") == "preload"
    }
    assert set(preloads) == {f"fonts/{family.font_file}" for family in script.FAMILIES}
    assert all(
        attrs["as"] == "font" and attrs["type"] == "font/woff2" and "crossorigin" in attrs
        for attrs in preloads.values()
    )
    links = {attrs.get("href") for attrs in page.attrs_of("a")}
    assert {f"fonts/{family.licence_file}" for family in script.FAMILIES} <= links


def test_style_sheet_declares_each_font_with_swap_the_weight_axis_and_the_subset_range(
    site: Path,
) -> None:
    css = (site / "style.css").read_text(encoding="utf-8")
    faces = re.findall(r"@font-face\s*\{([^}]*)\}", css)
    assert len(faces) == len(script.FAMILIES)
    for family, face in zip(script.FAMILIES, faces, strict=True):
        assert f'font-family: "{family.name}";' in face
        assert f'url("fonts/{family.font_file}")' in face
        assert "font-weight: 200 900;" in face
        assert "font-display: swap;" in face
        assert f"unicode-range: {script.UNICODES};" in face


@pytest.mark.parametrize(
    ("stack", "role"), [(FONT_TEXT, "serif"), (FONT_UI, "sans")], ids=["text", "ui"]
)
def test_a_font_stack_of_the_theme_starts_with_the_family_that_the_script_builds(
    stack: str, role: str
) -> None:
    [family] = [f for f in script.FAMILIES if f"-{role}-" in f.font_file]
    assert stack.startswith(f'"{family.name}", ')
