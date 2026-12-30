"""Build the two web fonts and their licence files from the pinned Google Fonts files.

Run `uv run python scripts/build_fonts.py` to rewrite `web/static/fonts/`. The inputs are
pinned by URL (a commit of `google/fonts`, because the two fonts have no release) and SHA-256; a
file whose hash differs stops the run before anything is written. A second run writes the same
bytes.

The fonts are Latin subsets of Young Serif and Rethink Sans (SIL OFL 1.1). They keep their
names, because neither licence file declares a Reserved Font Name (OFL FAQ, questions 2.6 and 5.7).
Neither source holds the narrow no-break space (U+202F), which the site sets before `? ! ;` and
between a figure and its unit; without a glyph the browser takes the space from another font.
The script adds an empty glyph of a fixed advance.
"""

import hashlib
import io
import logging
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph
from fontTools.varLib import instancer

logger = logging.getLogger(__name__)

FONTS_DIR = Path(__file__).resolve().parent.parent / "web" / "static" / "fonts"

UNICODES = (
    "U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, "
    "U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, "
    "U+FEFF, U+FFFD"
)
EXTRA_FEATURES = ["tnum", "lnum", "onum", "pnum"]
NARROW_NO_BREAK_SPACE = 0x202F
NARROW_SPACE_GLYPH = "uni202F"
TOTAL_BYTES_BELOW = 80_624
"""The two font files weigh less than the two of the site before them, in bytes."""
CHECKED_WEIGHTS = (400, 600, 700)
"""The weights of the site that the advance of U+202F is checked at: the three that
`web/static/charts.js` waits for."""


@dataclass(frozen=True)
class Family:
    """One font to build and the pinned inputs it comes from."""

    name: str
    narrow_space: int
    advance_range: tuple[int, int]
    font_url: str
    font_sha256: str
    licence_url: str
    licence_sha256: str
    font_file: str
    licence_file: str


GOOGLE_FONTS = "https://raw.githubusercontent.com/google/fonts"
YOUNG_SERIF = f"{GOOGLE_FONTS}/51aae4a01b9ac4d123d8e840ad6602af06f53ff6/ofl/youngserif"
RETHINK_SANS = f"{GOOGLE_FONTS}/456eaf569d256a8c35acff67b2e003e518bacc04/ofl/rethinksans"

FAMILIES = (
    Family(
        name="Young Serif",
        narrow_space=167,
        advance_range=(150, 185),
        font_url=f"{YOUNG_SERIF}/YoungSerif-Regular.ttf",
        font_sha256="42bb2602364b28569fdce5eeb6ab3d81cf8090ba81b211f1229ed69f33155523",
        licence_url=f"{YOUNG_SERIF}/OFL.txt",
        licence_sha256="737d8d343b674c6894f373de71a044b6782c130f2aebf180933d63ddf7a3dc19",
        font_file="young-serif-latin.woff2",
        licence_file="OFL-young-serif.txt",
    ),
    Family(
        name="Rethink Sans",
        narrow_space=177,
        advance_range=(160, 195),
        font_url=f"{RETHINK_SANS}/RethinkSans%5Bwght%5D.ttf",
        font_sha256="c700224149f9248587ccb1e1482bb01c1c779076c8c593720838877ad9643347",
        licence_url=f"{RETHINK_SANS}/OFL.txt",
        licence_sha256="453da5aa5ad479f38cfec84f83ea03fa89106e728e286272db8a4198d681a9db",
        font_file="rethink-sans-latin-wght.woff2",
        licence_file="OFL-rethink-sans.txt",
    ),
)

Fetch = Callable[[str], bytes]


def download(url: str) -> bytes:
    """Return the body of `url`."""
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            data: bytes = response.read()
    except urllib.error.URLError as error:
        raise ValueError(f"{url}: {error}") from error
    return data


def check_sha256(url: str, data: bytes, expected: str) -> None:
    """Raise `ValueError` that names `url` when the SHA-256 of `data` is not `expected`."""
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(f"{url}: SHA-256 is {actual}, expected {expected}")


def add_narrow_space(font: TTFont, advance: int) -> None:
    """Add an empty glyph for U+202F with a fixed `advance`, at every weight.

    A new glyph has no variation in `gvar`, so its advance does not move. The `HVAR` table is
    dropped: a browser reads the advances there first, and a glyph that has no entry in it takes
    the variation of another glyph. Without it the advances come from `gvar`, as the check reads
    them.
    """
    order = [*font.getGlyphOrder(), NARROW_SPACE_GLYPH]
    font.setGlyphOrder(order)
    font["glyf"].glyphs[NARROW_SPACE_GLYPH] = Glyph()
    font["glyf"].glyphOrder = order
    font["hmtx"][NARROW_SPACE_GLYPH] = (advance, 0)
    if "gvar" in font:
        font["gvar"].variations[NARROW_SPACE_GLYPH] = []
    if "HVAR" in font:
        del font["HVAR"]
    for table in font["cmap"].tables:
        if table.isUnicode():
            table.cmap[NARROW_NO_BREAK_SPACE] = NARROW_SPACE_GLYPH


def advance_at(font: TTFont, weight: int) -> int | None:
    """Return the advance of U+202F in `font` at `weight`, or None when it has no glyph for it.

    A font with a weight axis is read on a copy that is set at `weight`; one with no axis has
    one advance.
    """
    if NARROW_NO_BREAK_SPACE not in font.getBestCmap():
        return None
    if "fvar" in font:
        buffer = io.BytesIO()
        font.save(buffer)
        font = instancer.instantiateVariableFont(TTFont(buffer), {"wght": weight})
    advance: int = font["hmtx"][font.getBestCmap()[NARROW_NO_BREAK_SPACE]][0]
    return advance


def font_problems(font: TTFont, family: Family) -> list[str]:
    """Return what breaks the limits in one built font."""
    problems = []
    if font["name"].getDebugName(1) != family.name:
        problems.append(f"name ID 1 is not {family.name}")
    low, high = family.advance_range
    for weight in CHECKED_WEIGHTS:
        advance = advance_at(font, weight)
        if advance is None:
            problems.append("U+202F has no glyph")
            break
        if not low <= advance <= high:
            problems.append(f"U+202F advance {advance} out of range at weight {weight}")
    return problems


def build_font(source: bytes, family: Family) -> bytes:
    """Subset one font, add the narrow no-break space and return it as WOFF2."""
    font = TTFont(io.BytesIO(source), recalcTimestamp=False)
    options = subset.Options()
    options.layout_features = [*options.layout_features, *EXTRA_FEATURES]
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    options.notdef_outline = True
    options.recalc_timestamp = False
    subsetter = subset.Subsetter(options)
    subsetter.populate(unicodes=subset.parse_unicodes(UNICODES))
    subsetter.subset(font)
    add_narrow_space(font, family.narrow_space)
    font.flavor = "woff2"
    out = io.BytesIO()
    font.save(out)
    data = out.getvalue()
    problems = font_problems(TTFont(io.BytesIO(data)), family)
    if problems:
        raise ValueError(f"{family.font_file}: {'; '.join(problems)}")
    return data


def build(out_dir: Path, fetch: Fetch = download, families: Sequence[Family] = FAMILIES) -> None:
    """Download and check the inputs, build the fonts, then write the files to `out_dir`.

    Every hash is checked before the first font is built, and nothing is written until
    every font is built and checked.
    """
    inputs: dict[str, tuple[bytes, bytes]] = {}
    for family in families:
        font = fetch(family.font_url)
        check_sha256(family.font_url, font, family.font_sha256)
        licence = fetch(family.licence_url)
        check_sha256(family.licence_url, licence, family.licence_sha256)
        inputs[family.name] = (font, licence)
    files: dict[str, bytes] = {}
    fonts_size = 0
    for family in families:
        font, licence = inputs[family.name]
        files[family.font_file] = build_font(font, family)
        files[family.licence_file] = licence
        fonts_size += len(files[family.font_file])
    if fonts_size >= TOTAL_BYTES_BELOW:
        raise ValueError(f"the fonts weigh {fonts_size} bytes, the limit is {TOTAL_BYTES_BELOW}")
    write_all(out_dir, files)


def write_all(out_dir: Path, files: Mapping[str, bytes]) -> None:
    """Write each file of `files` to `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (out_dir / name).write_bytes(data)
        logger.info("wrote %s (%d bytes)", out_dir / name, len(data))


def main() -> int:
    """Rebuild `web/static/fonts/`."""
    logging.basicConfig(format="%(message)s")
    logger.setLevel(logging.INFO)
    try:
        build(FONTS_DIR)
    except ValueError as error:
        logger.error("%s", error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
