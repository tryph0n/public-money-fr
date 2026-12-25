import pytest
from markupsafe import Markup

from web.catalog import PAGES
from web.model import Code, Link, Page, PageLink, Paragraph
from web.typography import NARROW_NO_BREAK_SPACE as NNBSP
from web.typography import NO_BREAK_SPACE as NBSP
from web.typography import french
from web.writer import ENVIRONMENT, render_page


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("l'État", "l\u2019État"),
        ("Quoi ? Oui ! Non ; si", f"Quoi{NNBSP}? Oui{NNBSP}! Non{NNBSP}; si"),
        ("Question : « À propos »", f"Question{NBSP}: «{NBSP}À propos{NBSP}»"),
        ("3 %, 5 €, 87,7 Md€", f"3{NNBSP}%, 5{NNBSP}€, 87,7{NNBSP}Md€"),
        ("un taux de 3% en 2020 : rien, a 'b' c", f"un taux de 3% en 2020{NBSP}: rien, a 'b' c"),
        ("Un texte sans cas.", "Un texte sans cas."),
    ],
    ids=[
        "apostrophe",
        "narrow-before-signs",
        "no-break-colon-and-guillemets",
        "unit",
        "edges",
        "none",
    ],
)
def test_french_applies_each_rule_and_leaves_other_text(text: str, expected: str) -> None:
    assert french(text) == expected


def test_a_markup_value_reaches_the_page_unchanged() -> None:
    template = ENVIRONMENT.from_string("{{ value }}")
    assert template.render(value=Markup("l'État ?")) == "l'État ?"
    assert template.render(value="l'État ?") == f"l\u2019État{NNBSP}?"


def test_links_ids_and_code_text_keep_their_characters_and_text_is_set() -> None:
    url = "https://x.test/l'a ;b?x=1 %"
    path = "l'a ?.html"
    home = Page(path="index.html", menu_label="Accueil", title="Argent public")
    page = Page(
        path=path,
        menu_label="Menu",
        title="Titre",
        blocks=(Paragraph("Ça va ? <script>x</script>", Link("l'ami", url), PageLink("p", path)),),
        closing=(Paragraph(Code("l'a ?")),),
    )
    html = render_page(page, home, (page,))
    assert f'href="{url}"'.replace("'", "&#39;") in html
    assert f'href="{path}"'.replace("'", "&#39;") in html
    assert "<code>l&#39;a ?</code>" in html
    assert f"Ça va{NNBSP}? &lt;script&gt;x&lt;/script&gt;" in html
    assert "l\u2019ami" in html
    assert "<script>x</script>" not in html


def test_built_pages_show_the_rules_and_keep_the_hrefs_of_the_page_modules() -> None:
    home, *menu = PAGES
    html = {page.path: render_page(page, home, tuple(menu)) for page in PAGES}
    finances = html["finances-publiques.html"]
    assert "l\u2019État" in finances
    assert f"{NNBSP}?" in finances
    assert f"Question{NBSP}:" in finances
    for page in PAGES:
        links = [
            part
            for block in (
                *page.blocks,
                *page.closing,
                *(b for s in page.sections for b in s.blocks),
            )
            if isinstance(block, Paragraph)
            for part in block.parts
            if isinstance(part, Link | PageLink)
        ]
        for part in links:
            target = part.url if isinstance(part, Link) else part.path
            assert f'href="{target}"' in html[page.path]
