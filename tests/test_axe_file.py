"""The axe-core file of the browser tests is the pinned release, with its licence."""

import hashlib
import re
from pathlib import Path

AXE = Path(__file__).resolve().parent / "axe"


def test_axe_core_is_the_pinned_release_with_its_licence() -> None:
    record = (AXE / "README.md").read_text("utf-8")
    row = re.search(
        r"^\| `axe.min.js` \| `([\d.]+)` \| (\S+) \|.*\| `([0-9a-f]{64})` \|", record, re.M
    )
    assert row, "README.md has no row for axe.min.js"
    version, licence, sha = row.groups()
    data = (AXE / "axe.min.js").read_bytes()
    assert hashlib.sha256(data).hexdigest() == sha
    assert data.startswith(f"/*! axe v{version}\n".encode())
    assert licence == "MPL-2.0"
    assert "Mozilla Public License, version 2.0" in (AXE / "LICENSE").read_text("utf-8")
