"""Build the two web fonts and their licence files from the pinned Adobe releases.

Run `uv run python scripts/build_fonts.py` to rewrite `web/static/fonts/`. The inputs are
pinned by URL and SHA-256; a file whose hash differs stops the run before anything is
written. A second run writes the same bytes.

The fonts are subsets of Source Serif 4 and Source Sans 3 (SIL OFL 1.1) under the new
names "PMF Serif" and "PMF Sans", because the licence reserves the name "Source" and a
subset is a modified version. The licence files are copied byte for byte.
"""

import hashlib
import io
import logging
import re
import sys
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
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
SANS_NARROW_SPACE_ADVANCE = 170
# Name records that stay word for word: copyright, trademark, licence, licence URL.
KEPT_NAME_IDS = frozenset({0, 7, 13, 14})
SERIF_OPTICAL_SIZE = 20


@dataclass(frozen=True)
class Family:
    """One font to build and the pinned inputs it comes from."""

    name: str
    prefix: str
    old_names: tuple[str, ...]
    old_prefixes: tuple[str, ...]
    font_url: str
    font_sha256: str
    licence_url: str
    licence_sha256: str
    font_file: str
    licence_file: str


FAMILIES = (
    Family(
        name="PMF Serif",
        prefix="PMFSerif",
        old_names=("Source Serif 4 Variable", "Source Serif 4"),
        old_prefixes=("SourceSerif4Variable", "SourceSerif4"),
        font_url=(
            "https://raw.githubusercontent.com/adobe-fonts/source-serif/4.005R/"
            "WOFF2/VAR/SourceSerif4Variable-Roman.ttf.woff2"
        ),
        font_sha256="940a76eda1388de39d38c8e7a79bf6ea058a387faee0a9f33c8d25c6ba05e1be",
        licence_url=(
            "https://raw.githubusercontent.com/adobe-fonts/source-serif/4.005R/LICENSE.md"
        ),
        licence_sha256="75784a295293a8992f5a8d99210566e0064a012e6dab6731305e3787f15896c7",
        font_file="pmf-serif-latin-wght.woff2",
        licence_file="OFL-pmf-serif.txt",
    ),
    Family(
        name="PMF Sans",
        prefix="PMFSans",
        old_names=("Source Sans 3 VF", "Source Sans 3"),
        old_prefixes=("SourceSans3VF", "SourceSans3"),
        font_url=(
            "https://raw.githubusercontent.com/adobe-fonts/source-sans/3.052R/"
            "WOFF2/VF/SourceSans3VF-Upright.ttf.woff2"
        ),
        font_sha256="5f16566f7a40d39b339ad26be151fa5a1ab1f0c2574c7a2e619765584a1acbd8",
        licence_url=("https://raw.githubusercontent.com/adobe-fonts/source-sans/3.052R/LICENSE.md"),
        licence_sha256="89ad2c4f66dd29127527493e729c31e731f111cf10faf5774c3db9275ed0c22c",
        font_file="pmf-sans-latin-wght.woff2",
        licence_file="OFL-pmf-sans.txt",
    ),
)

Fetch = Callable[[str], bytes]


def download(url: str) -> bytes:
    """Return the body of `url`."""
    with urllib.request.urlopen(url, timeout=60) as response:  # noqa: S310
        data: bytes = response.read()
    return data


def check_sha256(url: str, data: bytes, expected: str) -> None:
    """Raise `ValueError` that names `url` when the SHA-256 of `data` is not `expected`."""
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(f"{url}: SHA-256 is {actual}, expected {expected}")


def rename(font: TTFont, family: Family) -> None:
    """Give every name record that holds the old family name the new name.

    Records 0, 7, 13 and 14 stay as published. Name ID 1 and the full name (ID 4) are
    exactly the family name.
    """
    spaced = re.compile("|".join(re.escape(n) for n in family.old_names))
    joined = re.compile("|".join(re.escape(n) for n in family.old_prefixes))
    names = font["name"]
    for record in list(names.names):
        if record.nameID in KEPT_NAME_IDS:
            continue
        text = str(record)
        new = joined.sub(family.prefix, spaced.sub(family.name, text))
        if new != text:
            record.string = new
    for name_id in (1, 4):
        names.setName(family.name, name_id, 3, 1, 0x409)
        names.setName(family.name, name_id, 1, 0, 0)


def widen_narrow_space(font: TTFont, advance: int) -> None:
    """Set the advance of the glyph of U+202F, keeping its left side bearing."""
    glyph = font.getBestCmap()[NARROW_NO_BREAK_SPACE]
    _, lsb = font["hmtx"][glyph]
    font["hmtx"][glyph] = (advance, lsb)


def build_font(source: bytes, family: Family) -> bytes:
    """Subset, pin, rename and widen one variable font; return it as WOFF2."""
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
    if "opsz" in {axis.axisTag for axis in font["fvar"].axes}:
        font = instancer.instantiateVariableFont(
            font, {"opsz": SERIF_OPTICAL_SIZE}, updateFontNames=False
        )
        font.recalcTimestamp = False
    rename(font, family)
    if family.name == "PMF Sans":
        widen_narrow_space(font, SANS_NARROW_SPACE_ADVANCE)
    font.flavor = "woff2"
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def build(out_dir: Path, fetch: Fetch = download) -> None:
    """Download and check the four inputs, then write the four files to `out_dir`.

    Every hash is checked before the first file is written.
    """
    files: dict[str, bytes] = {}
    for family in FAMILIES:
        font = fetch(family.font_url)
        check_sha256(family.font_url, font, family.font_sha256)
        licence = fetch(family.licence_url)
        check_sha256(family.licence_url, licence, family.licence_sha256)
        files[family.font_file] = build_font(font, family)
        files[family.licence_file] = licence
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
        logger.error("%s", error)  # noqa: TRY400
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
