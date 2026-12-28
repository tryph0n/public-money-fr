import json
from pathlib import Path

import pytest

from web.page_weight import PageFileError, file_weight, limit_error, main, page_files

SHEET = '<link rel="stylesheet" href="style.css">'


def write_page(folder: Path, html: str, css: str = "") -> None:
    (folder / "style.css").write_text(css)
    (folder / "p.html").write_text(html)


def chart_data(url: str) -> str:
    spec = {"spec": {"layer": [{"data": {"url": url}}]}, "options": {}}
    return f'<script type="application/json">{json.dumps(spec)}</script>'


def test_a_page_loads_its_files_once_each_and_not_the_files_that_it_only_links(
    tmp_path: Path,
) -> None:
    for name in ("a.js", "icon.svg", "a.woff2", "b.woff2", "rows.csv", "photo.png", "linked.pdf"):
        (tmp_path / name).write_bytes(b"x")
    (tmp_path / "base.css").write_text("/* url(old.png) */ p { cursor: url(#here), auto; }")
    write_page(
        tmp_path,
        '<link rel="icon" href="icon.svg"><link rel="preload" href="a.woff2" as="font">'
        + SHEET
        + '<script src="a.js"></script><a href="linked.pdf">file</a>'
        + '<link rel="license" href="linked.pdf"><img src="data:image/png;base64,AA">'
        + '<img srcset="photo.png 1x, photo.png 2x">'
        + chart_data("rows.csv"),
        '@import "base.css"; @font-face { src: url("a.woff2"); } @font-face { src: url(b.woff2); }',
    )
    assert sorted(file.name for file in page_files(tmp_path, "p.html")) == [
        "a.js",
        "a.woff2",
        "b.woff2",
        "base.css",
        "icon.svg",
        "p.html",
        "photo.png",
        "rows.csv",
        "style.css",
    ]


@pytest.mark.parametrize(
    ("html", "css", "url"),
    [
        pytest.param('<script src="https://x.org/a.js"></script>', "", "https://x.org/a.js"),
        pytest.param('<script src="//x.org/a.js"></script>', "", "//x.org/a.js"),
        pytest.param('<img src="/style.css">', "", "/style.css"),
        pytest.param('<img src="../style.css">', "", "../style.css"),
        pytest.param('<img src="missing.svg">', "", "missing.svg"),
        pytest.param(chart_data("https://x.org/a.csv"), "", "https://x.org/a.csv"),
        pytest.param('<p style="background: url(missing.png)">', "", "missing.png"),
        pytest.param("<style>p { background: url(missing.png) }</style>", "", "missing.png"),
        pytest.param(SHEET, "p { background: url(https://x.org/a.png); }", "https://x.org/a.png"),
        pytest.param(SHEET, "@import 'https://x.org/a.css';", "https://x.org/a.css"),
    ],
    ids=[
        "other-host",
        "protocol-relative",
        "leading-slash",
        "parent-folder",
        "file-not-built",
        "chart-spec",
        "style-attribute",
        "style-element",
        "sheet-url",
        "sheet-import",
    ],
)
def test_a_page_that_loads_a_file_the_site_does_not_hold_is_an_error(
    tmp_path: Path, html: str, css: str, url: str
) -> None:
    write_page(tmp_path, html, css)
    with pytest.raises(PageFileError) as raised:
        page_files(tmp_path, "p.html")
    assert f"loads {url}, which is not a file of the site" in str(raised.value)


def test_a_text_file_weighs_its_compressed_size_and_a_font_its_full_size(tmp_path: Path) -> None:
    for name in ("a.js", "a.woff2"):
        (tmp_path / name).write_bytes(b"x" * 10_000)
    assert file_weight(tmp_path / "a.js") < 100
    assert file_weight(tmp_path / "a.woff2") == 10_000


def test_a_page_at_its_limit_is_accepted_and_one_byte_above_is_an_error_that_names_it() -> None:
    assert limit_error("p.html", 5_000, 5_000) is None
    error = limit_error("p.html", 5_001, 5_000) or ""
    assert "p.html weighs 5,001 bytes, above the limit of 5,000 bytes" in error


def test_the_command_fails_on_a_heavy_page_and_gives_the_weight_of_each_page(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    write_page(tmp_path, SHEET, "p { background: url(big.png); }")
    (tmp_path / "light.html").write_text("")
    (tmp_path / "big.png").write_bytes(b"x")
    assert main([str(tmp_path)]) == 0

    (tmp_path / "big.png").write_bytes(b"x" * 2_000_000)
    assert main([str(tmp_path)]) == 1

    assert "p.html weighs 2,000," in caplog.text
    assert "light.html" not in caplog.text
    lines = capsys.readouterr().out.splitlines()
    assert [line.split(":")[0] for line in lines] == ["light.html", "p.html"] * 2


def test_the_command_fails_on_a_folder_with_no_page(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    assert main([str(tmp_path)]) == 1
    assert "no page in" in caplog.text
