import re
from pathlib import Path

import pytest
from markupsafe import Markup

from tests.test_import_boundaries import ROOT
from web.catalog import PAGES
from web.model import Code, Link, Page, PageLink, Paragraph
from web.typography import french
from web.writer import ENVIRONMENT, render_page

NNBSP = "\u202f"
NBSP = "\u00a0"
TEMPLATES_DIR = ROOT / "web" / "templates"
MARKUP_FILTERS = {"e", "escape", "tojson", "safe"}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("l'État", "l\u2019État"),
        ("Quoi ? Oui ! Non ; si", f"Quoi{NNBSP}? Oui{NNBSP}! Non{NNBSP}; si"),
        ("Question : « À propos »", f"Question{NBSP}: «{NBSP}À propos{NBSP}»"),
        ("3 %, 5 €, 87,7 Md€", f"3{NNBSP}%, 5{NNBSP}€, 87,7{NNBSP}Md€"),
        ("un taux de 3% en 2020", "un taux de 3% en 2020"),
        ("à 10:30", "à 10:30"),
        ("a 'b' c", "a 'b' c"),
        ("1'2", "1'2"),
        ("Un texte sans cas.", "Un texte sans cas."),
    ],
    ids=[
        "apostrophe",
        "narrow-before-signs",
        "no-break-colon-and-guillemets",
        "unit",
        "unit-without-space",
        "colon-after-a-number",
        "quotes-outside-a-word",
        "apostrophe-between-digits",
        "none",
    ],
)
def test_french_applies_each_rule_and_leaves_other_text(text: str, expected: str) -> None:
    assert french(text) == expected


def test_a_markup_value_reaches_the_page_unchanged() -> None:
    template = ENVIRONMENT.from_string("{{ value }}")
    assert template.render(value=Markup("l'État ?")) == "l'État ?"
    assert template.render(value="l'État ?") == f"l\u2019État{NNBSP}?"


def test_link_targets_and_code_text_keep_their_characters_and_link_text_is_set() -> None:
    url = "https://x.test/l'a ;b?x=1 %"
    path = "l'a ?.html"
    home = Page(path="index.html", menu_label="Accueil", title="Argent public")
    page = Page(
        path=path,
        menu_label="Menu",
        title="Titre",
        blocks=(Paragraph("Ça va ?", Link("l'ami", url), PageLink("p", path)),),
        closing=(Paragraph(Code("l'a ?")),),
    )
    html = render_page(page, home, (page,))
    assert f'href="{url}"'.replace("'", "&#39;") in html
    assert f'href="{path}"'.replace("'", "&#39;") in html
    assert "<code>l&#39;a ?</code>" in html
    assert f"Ça va{NNBSP}?" in html
    assert "l\u2019ami" in html


def test_built_home_page_shows_the_rules() -> None:
    home, *menu = PAGES
    html = render_page(home, home, tuple(menu))
    assert f"construction{NBSP}:" in html
    assert f"{NNBSP}?" in html
    assert "l\u2019" in html
    assert " ?" not in html


def unmarked_outputs(source: str) -> list[str]:
    """Return the `{{ }}` expressions of a template that sit in a tag, a script or a style and
    do not end in a filter that gives `Markup`.

    The writer applies the French typography to every output that is not `Markup`. This guard
    exists because the hook is opt-out: a later template that prints a value (`value`, `name`,
    `data-*`, a URL, script content) without a mark would get curly apostrophes and special
    spaces, so a filter option would no longer equal the label in the data, and no other test
    would fail.

    The guard reads the source with regular expressions, so it has known limits. It misses a `>`
    inside an earlier attribute value of the same tag (`<a title="a > b" href="{{ x }}">`), a
    conditional expression whose filter sits on one branch only (`{{ y if c else x|e }}`), and
    `{% print x %}` or `{% include %}` inside a tag. It over-flags a trim mark after the filter
    (`{{- x|e -}}`): write `{{ x|e }}`.
    """
    source = re.sub(r"\{#.*?#\}|\{%.*?%\}", "", source, flags=re.DOTALL)
    found = []
    for output in re.finditer(r"\{\{(.*?)\}\}", source, flags=re.DOTALL):
        before = source[: output.start()]
        in_tag = before.rfind("<") > before.rfind(">")
        opened = [m.group(1) for m in re.finditer(r"<(/?(?:script|style))\b", before, re.I)]
        in_raw_text = bool(opened) and opened[-1].lower() in {"script", "style"}
        last_filter = output.group(1).rsplit("|", 1)[-1].strip() if "|" in output.group(1) else ""
        if (in_tag or in_raw_text) and last_filter not in MARKUP_FILTERS:
            found.append(output.group(1).strip())
    return found


@pytest.mark.parametrize(
    "source",
    [
        '<option value="{{ v }}">',
        '<div data-spec="{{ spec|upper }}">',
        "<script>var s = {{ spec }};</script>",
        "<style>a {content: {{ x }}}</style>",
        "<SCRIPT>var s = {{ spec }};</SCRIPT>",
    ],
    ids=["attribute", "other-filter", "script", "style", "upper-case-tag"],
)
def test_template_guard_flags_an_unmarked_output_in_a_tag_script_or_style(source: str) -> None:
    assert unmarked_outputs(source)


def test_template_guard_accepts_text_and_marked_outputs() -> None:
    source = (
        '<p class="a">{{ text }}</p><a href="{{ url|e }}">{{ t }}</a>'
        "<script>{{ s|tojson }}</script>"
    )
    assert unmarked_outputs(source) == []


@pytest.mark.parametrize("template", sorted(TEMPLATES_DIR.glob("*.html")), ids=lambda p: p.name)
def test_each_output_in_a_tag_script_or_style_of_a_template_is_marked(template: Path) -> None:
    assert unmarked_outputs(template.read_text(encoding="utf-8")) == []
