"""The site serves the Vega scripts that Altair names, with their licence notices and a record."""

import hashlib
import re
import tomllib
from pathlib import Path

import pytest
from altair.vegalite.v6.display import VEGA_VERSION, VEGAEMBED_VERSION
from altair.vegalite.v6.schema import SCHEMA_VERSION

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "web" / "static" / "vendor"
SCRIPTS = ["vega", "vega-lite", "vega-embed"]
ROW = re.compile(
    r"^\| `(?P<file>[\w.-]+\.min\.js)` \| `(?P<version>[\d.]+)` \|"
    r" .* \| `(?P<sha>[0-9a-f]{64})` \|",
    re.M,
)
NOTICE_HEADER = re.compile(
    r"^==== (?P<package>\S+) (?P<version>\S+) \((?P<licence>[^)]+)\) ====$", re.M
)


def record() -> dict[str, dict[str, str]]:
    rows = ROW.finditer((VENDOR / "README.md").read_text("utf-8"))
    return {m["file"]: {"version": m["version"], "sha": m["sha"]} for m in rows}


def test_record_lists_the_three_scripts() -> None:
    assert set(record()) == {f"{name}.min.js" for name in SCRIPTS}


@pytest.mark.parametrize("name", SCRIPTS)
def test_script_file_has_the_sha256_of_its_record(name: str) -> None:
    data = (VENDOR / f"{name}.min.js").read_bytes()
    assert hashlib.sha256(data).hexdigest() == record()[f"{name}.min.js"]["sha"]


def test_vega_lite_script_is_the_version_of_the_installed_altair() -> None:
    data = (VENDOR / "vega-lite.min.js").read_bytes()
    in_script = re.search(rb'\bvar \w="(\d+\.\d+\.\d+)";', data[:2000])
    assert in_script is not None
    expected = SCHEMA_VERSION.removeprefix("v")
    assert in_script[1].decode() == expected
    assert record()["vega-lite.min.js"]["version"] == expected


@pytest.mark.parametrize(
    ("name", "major"), [("vega", VEGA_VERSION), ("vega-embed", VEGAEMBED_VERSION)]
)
def test_vega_and_vega_embed_have_the_major_version_that_altair_names(
    name: str, major: str
) -> None:
    assert record()[f"{name}.min.js"]["version"].split(".")[0] == major


def test_altair_is_a_dependency_of_the_project_and_not_of_a_group() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    assert any(d.startswith("altair") for d in project["project"]["dependencies"])
    assert not any(
        d.startswith("altair") for group in project["dependency-groups"].values() for d in group
    )
