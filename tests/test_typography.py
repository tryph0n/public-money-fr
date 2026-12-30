import datetime
import re
from html import unescape
from pathlib import Path

import pytest
from markupsafe import Markup

from tests.test_import_boundaries import ROOT
from web.catalog import SITE
from web.model import Code, Content, Link, Page, PageLink, Paragraph, Site
from web.typography import MINUS_SIGN, alphabetical, french, long_date, number, signed
from web.writer import ENVIRONMENT, question_title, render_page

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
        ("3 %, 5 €, 2,1 M€, 87,7 Md€", f"3{NNBSP}%, 5{NNBSP}€, 2,1{NNBSP}M€, 87,7{NNBSP}Md€"),
        ("87 points de PIB, 12 ETPT", f"87{NBSP}points de PIB, 12{NBSP}ETPT"),
        ("un taux de 3% en 2020", "un taux de 3% en 2020"),
        ("à 10:30", "à 10:30"),
        ("a 'b' c", f"a «{NBSP}b{NBSP}» c"),
        ('des "biens mal acquis"', f"des «{NBSP}biens mal acquis{NBSP}»"),
        ("Aide 'pour l'État'", f"Aide «{NBSP}pour l\u2019État{NBSP}»"),
        ("«Ségur investissement»", f"«{NBSP}Ségur investissement{NBSP}»"),
        (
            "programme « Restitution des 'biens' et des « avoirs » » et « autre »",
            f"programme «{NBSP}Restitution des “biens” et des “avoirs”{NBSP}» "
            f"et «{NBSP}autre{NBSP}»",
        ),
        ("un 'b ou un \"c", "un 'b ou un \"c"),
        ("5' et 10', 12\" et 15\"", "5' et 10', 12\" et 15\""),
        ("1'2", "1'2"),
        ("Un texte sans cas.", "Un texte sans cas."),
    ],
    ids=[
        "apostrophe",
        "narrow-before-signs",
        "no-break-colon-and-guillemets",
        "unit",
        "unit-in-letters",
        "unit-without-space",
        "colon-after-a-number",
        "single-quotes-outside-a-word",
        "double-quotes",
        "quotes-around-an-apostrophe",
        "guillemets-without-spaces",
        "guillemets-inside-guillemets",
        "odd-quotes",
        "unit-signs",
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


@pytest.mark.parametrize(
    ("title", "verb"),
    [
        ("L'État dépense-t-il trop ?", "dépense-t-il"),
        ("Où s'est-il éloigné ?", "s\u2019est-il"),
        ("Les comptes sont-elles justes & <sûrs> ?", "sont-elles"),
        ("Un rendez-vous en Outre-mer", None),
    ],
)
def test_a_title_keeps_a_verb_and_its_pronoun_in_one_element_and_escapes_the_rest(
    title: str, verb: str | None
) -> None:
    shown = question_title(title)

    assert re.findall(r'<span class="verb">(.*?)</span>', shown) == ([verb] if verb else [])
    assert unescape(re.sub(r"</?span[^>]*>", "", shown)) == french(title)
    assert "<sûrs>" not in shown


def test_link_targets_and_code_text_keep_their_characters_and_link_text_is_set() -> None:
    url = "https://x.test/l'a ;b?x=1 %"
    path = "l'a ?.html"
    content = Content(
        blocks=(Paragraph("Ça va ?", Link("l'ami", url), PageLink("p", path)),),
        closing=(Paragraph(Code("l'a ?")),),
    )
    page = Page(path=path, title="Titre", content=lambda _: content)
    html = render_page(Site(page, menu=()), page, content)
    assert f'href="{url}"'.replace("'", "&#39;") in html
    assert f'href="{path}"'.replace("'", "&#39;") in html
    assert "<code>l&#39;a ?</code>" in html
    assert f"Ça va{NNBSP}?" in html
    assert "l\u2019ami" in html


def test_built_home_page_shows_the_rules() -> None:
    html = render_page(SITE, SITE.home, SITE.home.content({}))
    assert f"{NNBSP}?" in html
    assert "l\u2019" in html
    assert " :" not in html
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


PLAIN_SPACE = re.compile(r" (?=[:;?!%»])|(?<=«) ")
SCRIPT_CODE = re.compile(
    r"""/\*.*?\*/|//[^\n]*|/[^/*\s][^/\n]*/|(?P<text>"[^"\n]*"|'[^'\n]*')""", re.DOTALL
)


def blank(match: re.Match[str]) -> str:
    """Return the same number of characters and the same lines, with no text in them."""
    return re.sub(r"[^\n]", "x", match[0])


def template_texts(source: str) -> str:
    """Return a template with its own text only: no Jinja part and no script."""
    return re.sub(
        r"\{#.*?#\}|\{%.*?%\}|\{\{.*?\}\}|<script\b.*?</script\b[^>]*>",
        blank,
        source,
        flags=re.DOTALL | re.IGNORECASE,
    )


def script_texts(source: str) -> str:
    """Return a script with the text of its strings only, each on its line.

    A template string can hold a value that holds another one, so the inner ones go first.

    Raises:
        ValueError: If a template string holds a form that this does not read (an object in a
            value): the check would else miss its text.
    """
    kept = list(re.sub(r"[^\n]", " ", source))

    def keep(match: re.Match[str]) -> str:
        if text := match.groupdict().get("text"):
            kept[match.start() : match.end()] = text
        return blank(match)

    source = SCRIPT_CODE.sub(keep, source)
    before = ""
    while before != source:
        before = source
        source = re.sub(r"\$\{[^{}`]*\}", blank, source)
        source = re.sub(r"(?P<text>`[^`$]*`)", keep, source)
    if "`" in source:
        raise ValueError("a template string is not read")
    return "".join(kept)


def plain_spaces(texts: str) -> list[int]:
    """Return the lines with a plain space where French sets a no-break one."""
    return [texts.count("\n", 0, found.start()) + 1 for found in PLAIN_SPACE.finditer(texts)]


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        (template_texts("<p>\nTotal : {{ a if b else c }}</p>"), [2]),
        (template_texts("<p>{# a : b #}Total&nbsp;: {{ a }}</p><script>a ? b : c</script>"), []),
        (template_texts("<SCRIPT>a ? b : c</SCRIPT >"), []),
        (script_texts('/* a : b */\nconst a = b ? "Total : " : "";'), [2]),
        (script_texts("a = b ? `${b ? `${c}, d` : e} : ${f}` : g;"), [1]),
        (script_texts('a = b ? `«\\u00a0${b ? c : "d"}\\u00a0»` : /[",]/.test(e) ? "f" : g;'), []),
    ],
    ids=[
        "template",
        "template-code",
        "upper-case-tag",
        "string",
        "string-in-a-string",
        "script-code",
    ],
)
def test_the_check_of_the_spaces_reads_the_texts_and_not_the_code(
    texts: str, expected: list[int]
) -> None:
    assert plain_spaces(texts) == expected


@pytest.mark.parametrize(
    "file",
    sorted([*TEMPLATES_DIR.glob("*.html"), *(ROOT / "web" / "static").glob("*.js")]),
    ids=lambda path: path.name,
)
def test_a_template_and_a_script_write_the_french_spaces_themselves(file: Path) -> None:
    """The writer sets the spaces of a value, but not those of the text of these files."""
    read = template_texts if file.suffix == ".html" else script_texts

    lines = plain_spaces(read(file.read_text(encoding="utf-8")))

    assert [f"{file.relative_to(ROOT)}:{line}" for line in lines] == []


@pytest.mark.parametrize(
    ("value", "decimals", "expected"),
    [
        (1234.5, 1, f"1{NNBSP}234,5"),
        (1234567.891, 2, f"1{NNBSP}234{NNBSP}567,89"),
        (999.0, 0, "999"),
        (0.0, 1, "0,0"),
        (-2.5, 0, f"{MINUS_SIGN}3"),
        (0.5, 0, "1"),
        (0.125, 2, "0,13"),
        (-0.0004, 0, "0"),
        (-1234.56, 1, f"{MINUS_SIGN}1{NNBSP}234,6"),
    ],
    ids=[
        "thousands",
        "millions",
        "no-separator",
        "zero",
        "tie-away-from-zero-negative",
        "tie-away-from-zero",
        "tie-exact-binary",
        "negative-rounded-to-zero",
        "negative-thousands",
    ],
)
def test_number_has_the_form_of_the_charts(value: float, decimals: int, expected: str) -> None:
    assert number(value, decimals) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param(922.31, "+922,3", id="above-zero"),
        pytest.param(-12.0, f"{MINUS_SIGN}12,0", id="below-zero"),
        pytest.param(0.04, "0,0", id="rounds-to-zero"),
    ],
)
def test_a_signed_number_shows_its_plus_sign_unless_it_rounds_to_zero(
    value: float, expected: str
) -> None:
    assert signed(value) == expected


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (datetime.date(2026, 3, 1), "1er\u00a0mars\u00a02026"),
        (datetime.date(2026, 11, 30), "30\u00a0novembre\u00a02026"),
    ],
)
def test_a_long_date_keeps_its_day_month_and_year_on_one_line(
    day: datetime.date, expected: str
) -> None:
    assert long_date(day) == expected


def test_a_name_with_an_accent_sorts_with_its_letter() -> None:
    names = ["Travail", "Économie", "Défense", "Enseignement scolaire", "Écologie"]

    assert sorted(names, key=alphabetical) == [
        "Défense",
        "Écologie",
        "Économie",
        "Enseignement scolaire",
        "Travail",
    ]
