"""The committed fonts keep the rules of their licence, and the build script checks its inputs."""

import hashlib
import importlib.util
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
FONTS_DIR = ROOT / "web" / "static" / "fonts"
MAX_BYTES = 60 * 1024
ADVANCE_RANGES = {"PMF Serif": (120, None), "PMF Sans": (160, 180)}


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


def font_problems(font: TTFont, size: int, name: str) -> list[str]:
    """Return what breaks the rules of the licence and the size limit in one font."""
    problems = []
    names = font["name"]
    if names.getDebugName(1) != name:
        problems.append("name ID 1 is not the PMF name")
    if any("Source" in str(r) for r in names.names if r.nameID not in (0, 7)):
        problems.append("a record other than 0 and 7 holds Source")
    for name_id in (13, 14):
        if names.getDebugName(name_id) is None:
            problems.append(f"record {name_id} is missing")
    advance = font["hmtx"][font.getBestCmap()[0x202F]][0]
    low, high = ADVANCE_RANGES[name]
    if advance < low or (high is not None and advance > high):
        problems.append("U+202F advance out of range")
    if size > MAX_BYTES:
        problems.append("file above 60 KB")
    return problems


def licence_problem(data: bytes, expected_sha256: str) -> list[str]:
    return [] if hashlib.sha256(data).hexdigest() == expected_sha256 else ["licence hash"]


def load(name: str) -> tuple[TTFont, int]:
    path = FONTS_DIR / FAMILIES[name].font_file
    return TTFont(path), path.stat().st_size


@pytest.mark.parametrize("name", ["PMF Serif", "PMF Sans"])
def test_committed_font_keeps_the_rules_of_the_licence(name: str) -> None:
    font, size = load(name)
    assert font_problems(font, size, name) == []


@pytest.mark.parametrize("name", ["PMF Serif", "PMF Sans"])
def test_committed_licence_file_is_the_pinned_one(name: str) -> None:
    data = (FONTS_DIR / FAMILIES[name].licence_file).read_bytes()
    assert licence_problem(data, FAMILIES[name].licence_sha256) == []


def set_advance(font: TTFont, advance: int) -> None:
    glyph = font.getBestCmap()[0x202F]
    font["hmtx"][glyph] = (advance, 0)


def other_name(font: TTFont) -> None:
    font["name"].setName("PMF Sans Bold", 1, 3, 1, 0x409)


def source_in_record(font: TTFont) -> None:
    font["name"].setName("SourceSans3VF-Bold", 6, 3, 1, 0x409)


def drop_licence(font: TTFont) -> None:
    font["name"].removeNames(nameID=13)


def drop_licence_url(font: TTFont) -> None:
    font["name"].removeNames(nameID=14)


@pytest.mark.parametrize(
    ("name", "damage", "problem"),
    [
        ("PMF Sans", other_name, "name ID 1 is not the PMF name"),
        ("PMF Sans", source_in_record, "a record other than 0 and 7 holds Source"),
        ("PMF Sans", drop_licence, "record 13 is missing"),
        ("PMF Sans", drop_licence_url, "record 14 is missing"),
        ("PMF Sans", lambda f: set_advance(f, 159), "U+202F advance out of range"),
        ("PMF Sans", lambda f: set_advance(f, 181), "U+202F advance out of range"),
        ("PMF Serif", lambda f: set_advance(f, 119), "U+202F advance out of range"),
    ],
    ids=[
        "wrong-name-id-1",
        "source-in-a-record",
        "no-licence-text",
        "no-licence-url",
        "sans-advance-too-narrow",
        "sans-advance-too-wide",
        "serif-advance-too-narrow",
    ],
)
def test_font_check_fails_on_a_font_that_breaks_a_rule(
    name: str, damage: Callable[[TTFont], None], problem: str
) -> None:
    font, size = load(name)
    damage(font)
    assert font_problems(font, size, name) == [problem]


def test_font_check_fails_on_a_file_above_60_kb() -> None:
    font, _ = load("PMF Sans")
    assert font_problems(font, MAX_BYTES + 1, "PMF Sans") == ["file above 60 KB"]


def test_licence_check_fails_on_a_changed_licence_file() -> None:
    family = FAMILIES["PMF Sans"]
    data = (FONTS_DIR / family.licence_file).read_bytes().replace(b"\r\n", b"\n")
    assert licence_problem(data, family.licence_sha256) == ["licence hash"]


def test_build_stops_on_a_wrong_hash_naming_the_file_and_writes_nothing(
    tmp_path: Path,
) -> None:
    serif, sans = script.FAMILIES
    bodies = {
        serif.font_url: b"not the font",
        serif.licence_url: b"",
        sans.font_url: b"",
        sans.licence_url: b"",
    }
    out = tmp_path / "fonts"
    with pytest.raises(ValueError, match=serif.font_url.rsplit("/", 1)[-1]):
        script.build(out, fetch=bodies.__getitem__)
    assert not out.exists()
