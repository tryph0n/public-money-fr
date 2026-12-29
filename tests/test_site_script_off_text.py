"""The texts of a built page with JavaScript off: none names a control or a missing file."""

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from tests.site_support import EXPECTED_PATHS
from web.catalog import SITE
from web.model import Cite, Column, Content, Page, Paragraph, Project, Row, Site, Table
from web.model import JsOnly as ScriptOnly
from web.writer import render_page

NOT_SHOWN = re.compile(
    r"(?<!\.)\bCSV\b|télécharg|\bboutons?\b|\bchoix\b|\bchoisi|sélectionn|\bcliqu|\bmenus?\b"
    r"|\bcurseur|\blistes? déroulante",
    re.IGNORECASE,
)
"""The words of a sentence about a control, a button or a file that a script gives. After a dot,
`csv` ends the name of a file of a producer (« À propos des données »)."""

TRUE_WITHOUT_SCRIPT = (
    "Sans choix de mission ni de programme",
    "Le choix de la mesure des intérêts",
    "pour l’année choisie",
    "choisie (fichier JSON)",
    "Les montants de la vue choisie, chaque année (fichier JSON)",
    "personne ne choisit une entrée à la main",
    "Les seuils sont un choix du projet",
)
"""The sentences that stay: the first holds for the table of the page, the second names a method
(« Cohérence de l’exécution »), not a control. The third is on a chart whose title gives the year at
opening. The two after it are titles of data files, in the list that replaces the CSV files. The
last two say who chose the entries and the thresholds of « Écarts marquants »."""


class Seen(HTMLParser):
    """Collect the text that a reader sees, without `js-only` parts and `hidden` elements."""

    VOID = {"meta", "link", "br", "img", "input", "hr"}
    HIDDEN_TAGS = {"script", "head", "style"}

    def __init__(self, with_script: bool) -> None:
        super().__init__()
        self.with_script = with_script
        self.hidden: list[bool] = []
        self.text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.VOID:
            return
        found = dict(attrs)
        script_only = "js-only" in (found.get("class") or "").split()
        self.hidden.append(
            tag in self.HIDDEN_TAGS
            or "hidden" in found
            or (script_only and not self.with_script)
            or (tag == "noscript" and self.with_script)
        )

    def handle_endtag(self, tag: str) -> None:
        if tag not in self.VOID and self.hidden:
            self.hidden.pop()

    def handle_data(self, data: str) -> None:
        if not any(self.hidden):
            self.text.append(data)


def seen_text(html: str, with_script: bool) -> str:
    reader = Seen(with_script)
    reader.feed(html)
    return "".join(reader.text)


def named_not_shown(text: str) -> list[str]:
    """Return the sentences of `text` that name a control, a button or a file."""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    return [
        s
        for s in sentences
        if NOT_SHOWN.search(s) and not any(allowed in s for allowed in TRUE_WITHOUT_SCRIPT)
    ]


@pytest.mark.parametrize("path", EXPECTED_PATHS)
def test_with_javascript_off_no_built_page_names_a_control_or_a_csv_file_it_does_not_show(
    site: Path, path: str
) -> None:
    html = (site / path).read_text("utf-8")

    assert named_not_shown(seen_text(html, with_script=False)) == []


def one_line(text: str) -> str:
    """Return the text on one line, with the number of each exhibit as `N`, as a sentence reads."""
    text = re.sub(r"\s+", " ", text.replace("\xa0", " "))
    return re.sub(r"graphique \d+", "graphique N", text)


@pytest.mark.parametrize(
    ("path", "off", "on"),
    [
        (
            "depenses.html",
            "Sans choix de mission ni de programme, le graphique additionne",
            "précaution. Sans choix de mission ni de programme",
        ),
        (
            "depenses.html",
            "de 10,0 M€. Effectifs : voté et exécuté",
            "de 10,0 M€. Le chemin de chaque programme est dans le fichier « Du budget voté",
        ),
        (
            "finances-publiques.html",
            "du budget général. Les montants nets",
            "du budget général. Le choix « Voir » montre deux des trois montants, ou les trois. "
            "Les montants nets",
        ),
        (
            "recettes-et-solde.html",
            "ne s’additionnent pas. Sous chaque graphique, le tableau donne le dernier mois "
            "publié de chaque année. Graphique",
            "ne s’additionnent pas. Le choix de l’année, au-dessus du graphique N, vaut aussi "
            "pour le graphique N. Sous chaque graphique, le tableau donne le dernier mois publié "
            "de chaque année ; le fichier CSV « Solde budgétaire de chaque mois, toutes les "
            "années » les donne tous. Graphique",
        ),
        (
            "ce-que-l-etat-possede-et-doit.html",
            "Le tableau donne le dernier mois de chaque année.",
            "Le tableau donne le dernier mois de chaque année ; le fichier CSV donne tous les "
            "mois.",
        ),
    ],
)
def test_a_paragraph_with_a_script_part_reads_well_in_both_states(
    site: Path, path: str, off: str, on: str
) -> None:
    html = (site / path).read_text("utf-8")

    assert off in one_line(seen_text(html, with_script=False))
    assert on in one_line(seen_text(html, with_script=True))


def test_the_guard_finds_a_text_that_names_a_control_and_lets_a_script_part_through() -> None:
    table = Table("A", (Column("B", 1),), (Row("x", (1.0,)),), caption="Un tableau")
    bad = Content(blocks=(Paragraph("Le choix « Voir » change le tableau. Un fait."), table))
    good = Content(
        blocks=(
            Paragraph("Un fait.", ScriptOnly(" Le choix « Voir » change le ", Cite(table))),
            table,
        )
    )

    def seen(content: Content) -> str:
        page = Page(
            path="x.html",
            title="Titre",
            content=lambda _: content,
            heading="Question ?",
            folder="overview",
        )
        site = Site(home=SITE.home, menu=(Project(name="Pages", pages=(page,)),))
        return seen_text(render_page(site, page, content), with_script=False)

    assert len(named_not_shown(seen(bad))) == 1
    assert named_not_shown(seen(good)) == []
