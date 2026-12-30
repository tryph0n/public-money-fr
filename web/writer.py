"""The writer: turns a page and its content (`web.model`) into an HTML file.

The engine escapes every text (`autoescape=True`): a label from an outside source that holds
`<script>` comes out as text. The `finalize` hook sets the French typography of each plain text; a
template marks every other value (URL, path, code text) with `|e`. The templates and the style
sheet are files of this package, so a page loads nothing from another host.

A chart comes out as its controls and one JSON data block, which `static/charts.js` draws; only a
page with a chart loads the chart scripts and `chart-themes.js`, the two chart configs that the
build makes from `web.theme`, as it makes `tokens.css`. Each chart comes with its table, which gives
the values to a reader that the drawing does not reach. The numbers of the exhibits and the form of
each number of a table or of a key figure are made here and in `web.exhibits` and `web.typography`,
never by a page. The ids of the sections and the contents come from `web.layout`.
"""

import re
import shutil
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup, escape

from core.publish.hub import dataset_url, repo_id
from web import download, model, theme, typography
from web.chart_look import themes_script
from web.exhibits import blocks_of, exhibits_of
from web.folders import folders_of, next_folder
from web.layout import SOURCES_HEADING, next_folder_id, opening_of, section_id, section_ids
from web.model import (
    BeforeComparing,
    Block,
    Chart,
    ChartRow,
    Cite,
    Code,
    Column,
    Content,
    Download,
    Entries,
    Fold,
    Inline,
    JsOnly,
    KeyFigure,
    Link,
    LinkLine,
    NotComputable,
    Option,
    Page,
    PageLink,
    Paragraph,
    Question,
    Row,
    SectionLink,
    Select,
    Site,
    SourceLink,
    Strong,
    Table,
    Value,
)
from web.share import share_of
from web.small_chart import HEIGHT, WIDTH
from web.sources import SourcesNote

PACKAGE_DIR = Path(__file__).resolve().parent
STATIC_DIR = PACKAGE_DIR / "static"


KINDS: dict[type, str] = {
    str: "text",
    Code: "code",
    Link: "link",
    PageLink: "page_link",
    Paragraph: "paragraph",
    Strong: "strong",
    Question: "question",
    LinkLine: "link_line",
    Chart: "chart",
    Table: "table",
    Cite: "cite",
    JsOnly: "js_only",
    SectionLink: "section_link",
    SourceLink: "source_link",
    Entries: "entries",
    Fold: "fold",
    BeforeComparing: "before_comparing",
    ChartRow: "chart_row",
}


def kind(item: Block | Inline) -> str:
    """Return the name of the template branch for a block or an inline part."""
    return KINDS[type(item)]


def finalize(value: object) -> object:
    """Apply the French typography to a plain text; leave any other value, `Markup` included."""
    if isinstance(value, str) and not hasattr(value, "__html__"):
        return typography.french(value)
    return value


ENVIRONMENT = Environment(
    finalize=finalize,
    loader=FileSystemLoader(PACKAGE_DIR / "templates"),
    autoescape=True,
    undefined=StrictUndefined,
    keep_trailing_newline=True,
    trim_blocks=True,
    lstrip_blocks=True,
)


INVERTED_VERB = re.compile(r"[\w’]+-(?:t-)?(?:ils?|elles?|on)\b")


def question_title(text: str) -> Markup:
    """Return a title with each verb and its pronoun (« dépense-t-il ») in one element.

    A browser may end a line at each hyphen, and « dépense-t- » alone at the end of a line is hard
    to read. The style sheet keeps the element on one line where it fits; a no-break hyphen (U+2011)
    would keep it everywhere, also where a large text then leaves the screen.
    """
    title = str(escape(typography.french(text)))
    return Markup(INVERTED_VERB.sub(r'<span class="verb">\g<0></span>', title))


ENVIRONMENT.filters["question_title"] = question_title
ENVIRONMENT.globals["kind"] = kind
ENVIRONMENT.globals["long_date"] = typography.long_date
ENVIRONMENT.globals["section_id"] = section_id
# `tojson` writes `<`, `>`, `&` and `'` as `\u003c` and so on (RFC 8259, section 7), so a value
# that holds `</script>` or `<!--` cannot end its data block (HTML standard, section "Restrictions
# for contents of script elements"). NaN is not JSON: it stops the build, not the chart of a reader.
ENVIRONMENT.policies["json.dumps_kwargs"] = {"ensure_ascii": False, "allow_nan": False}

GENERATED: dict[str, Callable[[], str]] = {
    "tokens.css": theme.tokens_css,
    "favicon.svg": theme.favicon_svg,
    "chart-themes.js": themes_script,
}


NO_VALUE = "pas de valeur"
"""The words of a cell for which the source gives no value."""


@dataclass(frozen=True)
class Cell:
    """A cell of a table as the template writes it.

    Attributes:
        text: The text of the value, or the words that say why there is none.
        number: Whether the cell is in a column of numbers, which is set on the right.
        missing: Whether the cell shows words in place of a value.
    """

    text: str
    number: bool
    missing: bool = False


def _cell(column: Column, value: Value) -> Cell:
    number = column.decimals is not None
    if value is None:
        return Cell(NO_VALUE, number, missing=True)
    if isinstance(value, NotComputable):
        return Cell(value.value, number, missing=True)
    if isinstance(value, str):
        return Cell(value, number)
    return Cell(typography.number(value, column.decimals or 0), True)


def table_rows(
    table: Table, choices: Mapping[str, tuple[str | float, str | float | None]] | None = None
) -> list[tuple[Row, list[Cell], bool]]:
    """Return each row of a table with its cells, the numbers in the form of the site.

    The last item says whether the choices of the page at opening hide the row (`choices` as
    `download.opening_choices` gives them).
    """
    return [
        (
            row,
            [_cell(column, value) for column, value in zip(table.columns, row.values, strict=True)],
            not download.row_shown(row.keys, choices or {}),
        )
        for row in table.rows
    ]


@dataclass(frozen=True)
class OpeningRows:
    """What the page says of a table that shows only some of its rows without JavaScript.

    Attributes:
        shown: The choices at opening whose rows the table shows, « Année : 2025 ».
        file: The file with every row, or None when no chart of the page gives one for the table.
    """

    shown: tuple[str, ...]
    file: Download | None


def _chosen(charts: Sequence[Chart], names: Collection[str]) -> list[tuple[Select, Option]]:
    """Return each control of these names with its option at opening, in the order of the page."""
    controls = {control.name: control for chart in charts for control in chart.controls}
    return [
        (control, option)
        for name, control in controls.items()
        if name in names
        for option in control.options
        if option.value == control.chosen
    ]


def choice_words(
    table: Table,
    charts: Sequence[Chart],
    choices: Mapping[str, tuple[str | float, str | float | None]],
) -> str:
    """Return the choices at opening that a table follows, in words: « Agriculture, 2025 ».

    A choice that keeps every row says nothing. `said` of `download.js` gives the same words for
    each later choice.

    Args:
        table: A table of the page.
        charts: The charts of the page, whose controls the keys of the rows name.
        choices: The choices of the page at opening (`download.opening_choices`).
    """
    followed = {name for row in table.rows for name in row.keys if name in choices}
    narrowing = {name for name in followed if choices[name][0] != choices[name][1]}
    return ", ".join(option.text for _, option in _chosen(charts, narrowing))


def opening_rows(
    table: Table,
    content: Content,
    charts: Sequence[Chart],
    choices: Mapping[str, tuple[str | float, str | float | None]],
) -> OpeningRows | None:
    """Return the choices that hide rows of a table at opening and its file, None if none does.

    Args:
        table: A table of the page.
        content: What the page shows, with its files.
        charts: The charts of the page, whose controls the keys of the rows name.
        choices: The choices of the page at opening (`download.opening_choices`).
    """
    hiding = {
        name
        for row in table.rows
        for name, key in row.keys.items()
        if not download.row_shown({name: key}, choices)
    }
    if not hiding:
        return None
    names = {chart.file for chart in charts if chart.table == table}
    return OpeningRows(
        tuple(f"{control.label} : {option.text}" for control, option in _chosen(charts, hiding)),
        next((item for item in content.downloads if item.name in names), None),
    )


def break_place(table: Table) -> int | None:
    """Return the place of the row before which the line of the break of a table goes.

    The name of each row is its year, from the first to the last or the other way.
    """
    if table.broken is None:
        return None
    before = [int(row.name) < table.broken.year for row in table.rows]
    return next((at for at in range(1, len(before)) if before[at] != before[at - 1]), None)


LONG_WORD = 12
"""The letters over which a word of a header is wider than a fourth of the screen of a phone."""


def figures_paired(table: Table) -> bool:
    """Say whether a phone puts the four figures of a row on two lines, two by two.

    It does so when a header has a long word (« Administrations »): four columns of that width would
    make the table scroll. On the narrowest phones, the style sheet pairs any four figures.
    """
    headers = [column.header for column in table.columns if not column.phrase]
    return len(headers) == 4 and any(
        len(word) > LONG_WORD for header in headers for word in header.split()
    )


ENVIRONMENT.globals["figures_paired"] = figures_paired
ENVIRONMENT.globals["table_rows"] = table_rows
ENVIRONMENT.globals["break_place"] = break_place
ENVIRONMENT.globals["choice_words"] = choice_words
ENVIRONMENT.globals["opening_rows"] = opening_rows
ENVIRONMENT.globals["data_file"] = download.data_file


def figure_text(figure: KeyFigure) -> str:
    """Return the number of a key figure and its unit, as the one text that the page keeps whole.

    The typography of the site then sets the space between them (`web.typography.french`).
    """
    return f"{typography.number(figure.value, figure.decimals)} {figure.unit}"


ENVIRONMENT.globals["figure_text"] = figure_text


def source_line(chart: Chart) -> str:
    """Return what follows the number under a chart: its accounting system, then its sources."""
    word = "Sources" if len(chart.sources) > 1 else "Source"
    producers = typography.list_of(list(chart.sources))
    return f"{typography.capital(chart.system)}. {word} : {producers}."


ENVIRONMENT.globals["small_chart_size"] = (WIDTH, HEIGHT)
ENVIRONMENT.globals["source_line"] = source_line
ENVIRONMENT.globals["reading_shown"] = download.reading_shown


def first_readers(charts: Sequence[Chart]) -> dict[str, Chart]:
    """Return the first chart that reads each control, by the name of the control.

    The page shows a control once, with that chart, also when several charts read it.

    Raises:
        ValueError: If two controls that differ have one name, because every chart would then read
            the first of them.
    """
    controls: dict[str, Select] = {}
    readers: dict[str, Chart] = {}
    for chart in charts:
        for control in chart.controls:
            if controls.setdefault(control.name, control) != control:
                raise ValueError(f"two controls of the page have the name {control.name}")
            readers.setdefault(control.name, chart)
    return readers


def render_page(
    site: Site,
    page: Page,
    content: Content,
    sources: SourcesNote | None = None,
    file_sources: Mapping[str, SourcesNote] | None = None,
    contents: Mapping[str, Content] | None = None,
) -> str:
    """Return the HTML of `page`, one of the pages of `site`.

    Args:
        site: The pages and the menu.
        page: The page to write.
        content: What the page shows.
        sources: The block « Sources et méthode », which the build makes from the marts of the
            page; None for a page with no published mart. The download buttons of the page are in
            it.
        file_sources: The credit of each file of the page, by the name of its download: the
            sources of its marts.
        contents: The content of each page of the site, by its path, for the summaries that the
            home page and the folder of the next page show; without it, a folder shows its
            question alone.
    """
    exhibits = exhibits_of(content)
    charts = list(exhibits.charts)
    ids = section_ids(content, exhibits)
    settings = (
        download.settings(page, content, file_sources or {})
        if content.downloads and sources is not None
        else None
    )
    project = site.project_of(page)
    shown = site.projects if page == site.home and project is None else ()
    return ENVIRONMENT.get_template("page.html").render(
        site_name=model.SITE_NAME,
        site=site,
        page=page,
        content=content,
        share=share_of(site, page, content),
        theme_key=theme.THEME_KEY,
        charts=charts,
        has_entries=any(isinstance(block, Entries) for block in blocks_of(content)),
        exhibits=exhibits,
        section_ids=ids,
        opening=opening_of(
            content,
            ids,
            in_project=project is not None,
            has_sources=sources is not None,
        ),
        sources_heading=SOURCES_HEADING,
        projects=[(each, folders_of(each, contents or {})) for each in shown],
        next_folder=next_folder(project, page, contents or {}) if project else None,
        next_folder_id=next_folder_id(content, ids),
        first_readers=first_readers(charts),
        sources=sources,
        download=settings,
        file_titles={item.name: item.title for item in content.downloads},
        opening_choices=download.opening_choices(page, content) if settings else {},
        datasets=[
            (repo_id(dataset), dataset_url(repo_id(dataset)))
            for dataset in dict.fromkeys(ref.dataset for ref in page.marts)
        ],
    )


def write_site(
    site: Site,
    contents: Mapping[str, Content],
    folder: Path,
    sources: Mapping[str, SourcesNote] | None = None,
    file_sources: Mapping[str, Mapping[str, SourcesNote]] | None = None,
) -> list[Path]:
    """Write the pages, the static tree and the files made from `web.theme`; return them all.

    Args:
        site: The pages and the menu.
        contents: The content of each page of the site, by the path of the page.
        folder: The folder to write into.
        sources: The block « Sources et méthode » of each page that has one, by the path of the
            page.
        file_sources: The credit of each file of each page, by the path of the page and the name of
            its download.

    Raises:
        DownloadError: If a download or a table of a page is not usable
            (`web.download.data_tables`).
        SourceError: If a page links a source that it does not credit, or that has no name
            (`web.sources.SourcesNote.file_of`).

    Each page is made before the first file is written, so an error leaves no half of a site.
    """
    notes = sources or {}
    files = file_sources or {}
    tables = {
        page.path: download.data_tables(
            page, contents[page.path], notes.get(page.path), files.get(page.path, {})
        )
        for page in site.pages
    }
    texts = {
        page.path: render_page(
            site, page, contents[page.path], notes.get(page.path), files.get(page.path), contents
        )
        for page in site.pages
    }
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for page in site.pages:
        target = folder / page.path
        target.write_text(texts[page.path], encoding="utf-8")
        written.append(target)
        for item in contents[page.path].downloads:
            target = folder / download.data_file(page, item)
            target.write_text(download.data_text(tables[page.path][item.name]), encoding="utf-8")
            written.append(target)
    for asset in sorted(STATIC_DIR.rglob("*")):
        if asset.is_file():
            target = folder / asset.relative_to(STATIC_DIR)
            target.parent.mkdir(parents=True, exist_ok=True)
            written.append(Path(shutil.copy(asset, target)))
    for name, make_text in GENERATED.items():
        target = folder / name
        target.write_text(make_text(), encoding="utf-8")
        written.append(target)
    return written
