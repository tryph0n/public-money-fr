"""The site serves the Vega scripts that Altair names, the French date locale and their notices."""

import hashlib
import re
import tomllib
from pathlib import Path

import pytest
from altair.vegalite.v6.display import VEGA_VERSION, VEGAEMBED_VERSION
from altair.vegalite.v6.schema import SCHEMA_VERSION

from web.build import main

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "web" / "static" / "vendor"
SCRIPTS = ["vega", "vega-lite", "vega-embed"]
TIME_LOCALE = "d3-time-format-fr-FR.json"
FILES = [*(f"{name}.min.js" for name in SCRIPTS), TIME_LOCALE]
ROW = re.compile(
    r"^\| `(?P<file>[\w.-]+)` \| `(?P<version>[\d.]+)` \|"
    r" .* \| `(?P<sha>[0-9a-f]{64})` \|",
    re.M,
)
NOTICE_HEADER = re.compile(
    r"^==== (?P<package>\S+) (?P<version>\S+) \((?P<licence>[^)]+)\) ====$", re.M
)

# Packages that a bundle holds, with their licence, for the examples of the ticket and one
# package of the Vega-Lite and Vega bundles.
PACKAGES_IN_NOTICE = {
    "vega": {"d3-array": "ISC", "d3-scale": "ISC", "vega-util": "BSD-3-Clause"},
    "vega-lite": {"vega-lite": "BSD-3-Clause", "vega-util": "BSD-3-Clause"},
    "vega-embed": {"semver": "ISC", "fast-json-patch": "MIT", "vega-embed": "BSD-3-Clause"},
}


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("site")
    assert main([str(folder)]) == 0
    return folder


def record() -> dict[str, dict[str, str]]:
    rows = ROW.finditer((VENDOR / "README.md").read_text("utf-8"))
    return {m["file"]: {"version": m["version"], "sha": m["sha"]} for m in rows}


def test_record_lists_the_three_scripts_and_the_time_locale() -> None:
    assert set(record()) == set(FILES)


@pytest.mark.parametrize("name", FILES)
def test_file_has_the_sha256_of_its_record(name: str) -> None:
    data = (VENDOR / name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == record()[name]["sha"]


def test_time_locale_has_the_version_of_the_package_in_the_bundle_of_vega() -> None:
    notice = (VENDOR / "LICENSES-vega.txt").read_text("utf-8")
    in_bundle = {m["package"]: m["version"] for m in NOTICE_HEADER.finditer(notice)}
    assert record()[TIME_LOCALE]["version"] == in_bundle["d3-time-format"]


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


@pytest.mark.parametrize("name", SCRIPTS)
def test_built_site_holds_the_script_and_a_notice_with_the_licence_of_some_packages_of_its_bundle(
    site: Path, name: str
) -> None:
    assert (site / "vendor" / f"{name}.min.js").read_bytes() == (
        VENDOR / f"{name}.min.js"
    ).read_bytes()
    notice = (site / "vendor" / f"LICENSES-{name}.txt").read_text("utf-8")
    blocks = notice.split("==== ")[1:]
    licences = {m["package"]: m["licence"] for m in NOTICE_HEADER.finditer(notice)}
    assert PACKAGES_IN_NOTICE[name].items() <= licences.items()
    assert all(len(block.split("\n\n", 1)[1].strip()) > 100 for block in blocks)


def test_altair_is_a_dependency_of_the_project_and_not_of_a_group() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    assert any(d.startswith("altair") for d in project["project"]["dependencies"])
    assert not any(
        d.startswith("altair") for group in project["dependency-groups"].values() for d in group
    )
