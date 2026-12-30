"""The site and its pages as data: what a page is, the marts it reads, its content, the projects.

No HTML, no file, no network.
"""

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from numbers import Real
from typing import Any, Protocol, SupportsFloat

import pandas as pd

from core.publish.mart import Mart
from web import theme

SITE_NAME = "Argent public"
"""The name of the site: the title of the home page, the end of the other titles, the wordmark and
the footer."""


@dataclass(frozen=True)
class Link:
    """A link to another site: `url` is absolute (`https://...`)."""

    text: str
    url: str


@dataclass(frozen=True)
class PageLink:
    """A link to a page of the site, by its path (for example `index.html`).

    With `heading`, it leads to the section of that page with this heading: the site writes the id.
    """

    text: str
    path: str
    heading: str | None = None


@dataclass(frozen=True)
class Code:
    """A short text set in code type, such as the name of a dataset."""

    text: str


@dataclass(frozen=True)
class Strong:
    """A short text set in bold, such as the state of a page."""

    text: str


@dataclass(frozen=True)
class Cite:
    """A link to an exhibit of the page: the site writes its number and its id.

    The sentence names the block that it cites, never « graphique 2 » or `#graphique-2`, because a
    number written by hand goes false when a chart is added above it. The exhibit may come later on
    the page. A page that does not hold it stops the build.
    """

    target: "Chart | Table"


@dataclass(frozen=True)
class SectionLink:
    """A link to a section of the page: the site writes the id, which it makes from the heading.

    A page that does not hold the section stops the build.
    """

    text: str
    section: "Section"


@dataclass(frozen=True)
class SourceLink:
    """A link to the page that the files of one source come from, by the id of the source.

    The build writes the address and a short French name (`web.source_names.file_name`), so a page
    types neither. A source that the page does not credit, or one with no name, stops the build.
    """

    source_id: str


@dataclass(frozen=True, init=False)
class JsOnly:
    """A part of a paragraph that only a reader with JavaScript has a use for.

    A sentence about a control or a button names a thing that does not show without a script, so
    the part hides with the script off (class `js-only`). A paragraph reads well with and without
    it: the part holds its own full stops and the space that follows them.
    """

    parts: tuple["Inline", ...]

    def __init__(self, *parts: "Inline") -> None:
        object.__setattr__(self, "parts", parts)


Inline = str | Code | Link | PageLink | Strong | Cite | SectionLink | SourceLink | JsOnly


@dataclass(frozen=True, init=False)
class Paragraph:
    """A paragraph made of plain text, links and bold text, in reading order."""

    parts: tuple[Inline, ...]

    def __init__(self, *parts: Inline) -> None:
        object.__setattr__(self, "parts", parts)


@dataclass(frozen=True)
class Question:
    """The question that a project answers, set in the serif larger than the body."""

    text: str


@dataclass(frozen=True)
class LinkLine:
    """A line that holds one link and nothing else."""

    link: Link


@dataclass(frozen=True)
class Option:
    """One choice of a control: the value that the charts and the tables read, and its text.

    Attributes:
        value: The value that the charts and the tables read.
        text: The text of the choice.
        of: Only for a control that follows another (`Select.follows`): the values of the leader
            for which this choice shows. Empty: the choice shows for each value of the leader.
            A leader at the value that keeps every row shows every choice.
    """

    value: str | float
    text: str
    of: tuple[str | float, ...] = ()


@dataclass(frozen=True)
class Select:
    """A control of a page with one choice: a list, or words side by side for a view.

    The control stands on its own in the page, not in a chart, so a table, a download and a chart
    drawn by another tool read it too: by its element, on the `input` event.

    Attributes:
        name: Name of the control and of the chart parameter that reads it, an ASCII identifier.
        label: Text of the label.
        options: The choices, all with a number or all with a text as their value.
        chosen: The value chosen when the page opens.
        follows: The control whose choice narrows the options of this one, or None. The options
            name the values of that control that they go with (`Option.of`). A chart lists the
            leader before the control that follows it.
        view: Whether the choice is how one chart shows its values, not which rows the page shows.
            The table and the file of the chart then hold the values of every view, so no download
            declares the control and no row of a table names it.
    """

    name: str
    label: str
    options: tuple[Option, ...]
    chosen: str | float
    follows: "Select | None" = None
    view: bool = False

    def __post_init__(self) -> None:
        if not (self.name.isascii() and self.name.isidentifier()):
            raise ValueError(f"control {self.name!r}: Vega needs an ASCII identifier as the name")
        values = [option.value for option in self.options]
        if self.chosen not in values:
            raise ValueError(f"control {self.name}: {self.chosen!r} is not one of its options")
        if len({isinstance(value, str) for value in values}) > 1:
            raise ValueError(f"control {self.name}: its values mix texts and numbers")
        leader = self.follows
        for option in self.options:
            if option.of and leader is None:
                raise ValueError(
                    f"control {self.name}: option {option.value!r} has `of`"
                    " and the control follows none"
                )
            for value in option.of:
                if leader is not None and value not in [o.value for o in leader.options]:
                    raise ValueError(
                        f"control {self.name}: option {option.value!r} goes with {value!r}, which "
                        f"is not one of the options of {leader.name}"
                    )

    @staticmethod
    def shows(option: Option, leader_value: str | float, leader_all: str | float | None) -> bool:
        """Whether an option shows when the leader has a value; `leader_all` keeps every row."""
        return not option.of or leader_value == leader_all or leader_value in option.of

    @property
    def element_id(self) -> str:
        """The id of the HTML element of the control."""
        return f"filtre-{self.name}"

    @property
    def is_numeric(self) -> bool:
        """Whether the values are numbers, which the HTML element gives back as texts."""
        return not isinstance(self.chosen, str)


@dataclass(frozen=True)
class Filter:
    """A control of a page, as the download and the tables read it: the column that it filters.

    A row is kept when its value in the column of the filter is the value chosen, or when the choice
    is `unfiltered`. The column is `column` when it is given, else the name of the control
    (`Select.name`).

    Attributes:
        control: The control. A chart of the page shows it and reads it (`web.charts.chart`).
        unfiltered: The value of the option that keeps every row, such as « Toutes les années »;
            None when no option does. It is one of the options of the control. Each download that
            declares the control gives the same value.
        column: The column of the rows that the control filters; None for the column that has the
            name of the control. A page gives it when two controls of the page cannot have the name
            of the column that they filter.
    """

    control: Select
    unfiltered: str | float | None = None
    column: str | None = None

    @property
    def column_name(self) -> str:
        """The name of the column that the control filters."""
        return self.column if self.column is not None else self.control.name


@dataclass(frozen=True, eq=False)
class Download:
    """One CSV file of a page: its rows, the marts they come from, and the filters that choose.

    A page has one for each set of rows that a reader may want (revenue of every year, the balance
    of one year), in `Content.downloads`. The build writes the rows in a data file of the site, and
    the browser makes the file from the rows that the choices of the reader keep
    (`web/static/download.js`).

    Attributes:
        name: Start of the name of the file, in lower-case ASCII letters, digits and hyphens
            (`depenses`); the choices of the reader follow (`depenses-2024.csv`). Two downloads
            of a page have two names.
        title: What the file holds, for the button and the credit (`Recettes de chaque année`).
        rows: The rows of the file, with its columns. A column holds numbers, texts, booleans or
            dates; a missing value is `None` or `NaN`. The values are written as they are, with
            no French typography.
        marts: The marts that the rows come from, among the marts of the page. The credit lines of
            the file name the sources of these marts and no others.
        filters: The controls that choose among the rows. The controls of all the downloads of a
            page together are those that its charts show, no more and no fewer: a control left out
            would let a file hold rows that the page does not show.
    """

    name: str
    title: str
    rows: pd.DataFrame
    marts: tuple["MartRef", ...]
    filters: tuple[Filter, ...] = ()


@dataclass(frozen=True)
class KeyItem:
    """One stage of the key of a chart: a small bar in its colour, then its name.

    Attributes:
        text: The name of the stage on this chart (« Budget voté », « Encaissé »).
        concept: The concept that the bars are about, a colour of `web.theme.TONES`.
        stage: The stage of the budget, which gives the form: an outline when it is voted.
    """

    text: str
    concept: str
    stage: str


def _plain_keys(keys: Mapping[str, Any]) -> dict[str, str | float]:
    """Return the choices of a row or of a reading, each NumPy number as a plain number."""
    return {name: key.item() if hasattr(key, "item") else key for name, key in keys.items()}


@dataclass(frozen=True)
class Break:
    """A year from which a series counts another thing, so its amounts do not compare across it.

    A page declares its break once, and its drawing, its sentence and its table read this one value.

    Attributes:
        year: The first year of the new measure.
    """

    year: int

    @property
    def label(self) -> str:
        """The words that mark the break on a drawing and in a table."""
        return f"Rupture de {self.year}"

    def within(self, years: Iterable[int]) -> bool:
        """Tell whether the years go over the break: a series on one side of it has none to show."""
        return len({year < self.year for year in years}) > 1


@dataclass(frozen=True)
class Reading:
    """What a chart says in words: its last figure, and one sentence that reads its values.

    `web.readings` makes it from the values, so that no page types a year or a value.

    Attributes:
        sentence: The sentence under the drawing, which a screen reader reads in its place.
        figure: The last value that exists, with its unit; empty when there is none.
        beside: What follows the figure: its date, then what it measures when the title does not
            say it (« en 2025, un déficit »).
        keys: The choice of each control that the reading is for, by the name of the control:
            `{"mission": "Défense", "programme": "tous"}`. A control that does not change what the
            reading says is left out. The page shows the reading when each value is the one chosen,
            and not also when the choice keeps every row, as for a row of a table (`Row.keys`): the
            total of all the missions has a reading of its own.
        broken: The break of the series, which the sentence does not compare across.
    """

    sentence: str
    figure: str = ""
    beside: str = ""
    keys: Mapping[str, str | float] = field(default_factory=dict)
    broken: Break | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "keys", _plain_keys(self.keys))
        _check_text("the sentence of a chart", self.sentence)
        if self.figure:
            _check_text(f"the date of the figure {self.figure!r}", self.beside)


@dataclass(frozen=True)
class Chart:
    """A chart with its title and its controls, made by `web.charts.chart`.

    The build refuses a chart with no table, no source, no accounting system and no reading, and
    names it (`web.exhibits.exhibits_of`).

    Attributes:
        title: The heading of the chart.
        spec: The spec, as the JSON object that vega-embed draws.
        options: The options of vega-embed.
        texts: The French form of each string of the spec that is not in French typography. The
            page shows it in place of the string, which stays the key of the rows.
        controls: The controls that the chart reads.
        system: The accounting system of the amounts (« comptabilité budgétaire de l’État »), or
            the name of a series that is in none (« série d’Eurostat »). One chart has one system.
        sources: The producers of the values, each as a short name with what it publishes when the
            name does not say it.
        readings: The last figure and the sentence of the drawing: one reading, or one for each
            choice when the choices change what the chart draws. The build refuses a choice with no
            reading or with two (`web.download.data_tables`).
        key: The name of each stage, when the chart draws two stages with no name beside them.
        table: The values that the chart draws, for a reader that the drawing does not reach: it is
            hidden from screen readers, and a page without JavaScript shows none. With no caption,
            it stands under the chart, whose title is its caption. With a caption, it is a table of
            the page (« Tableau N »), which the page puts where it wants, also in a `Fold`; several
            charts can then name it, and « Voir le tableau » of each goes to it.
        file: The name of the `Download` that holds the values of the chart.
        note: How to read the drawing where the drawing alone would mislead, such as a mark that is
            not at its scale. It is under the drawing, and absent with it when no script runs.
    """

    title: str
    spec: Mapping[str, Any]
    options: Mapping[str, Any]
    texts: Mapping[str, str]
    controls: tuple[Select, ...] = ()
    system: str = ""
    sources: tuple[str, ...] = ()
    readings: tuple[Reading, ...] = ()
    key: tuple[KeyItem, ...] = ()
    table: "Table | None" = None
    file: str = ""
    note: str | None = None


MAX_DECIMALS = 6


class NotComputable(Enum):
    """The marker of a result with no input, not `None` (a value that the source lacks).

    A table shows it as the words « non calculable ». A page says the reason in a sentence under the
    exhibit (`docs/wording_rules.md`).
    """

    VALUE = "non calculable"


NOT_COMPUTABLE = NotComputable.VALUE
"""The value of a cell that cannot be computed: the inputs of the result are missing."""

Value = SupportsFloat | str | NotComputable | None


@dataclass(frozen=True)
class Column:
    """A column of a table that follows the column of the row names.

    Attributes:
        header: Text of the header, with its unit when the values have one. Not empty.
        decimals: The number of decimals of each value, the same for the whole column; the values
            are numbers. None for a column of texts, such as the years that a series covers.
        phrase: Whether each text is a phrase, not a word or a date. On a phone the column then has
            its own line under the figures of the row, not a quarter of the screen.
    """

    header: str
    decimals: int | None = None
    phrase: bool = False

    def __post_init__(self) -> None:
        _check_text("a column header", self.header)
        if self.decimals is not None and not 0 <= self.decimals <= MAX_DECIMALS:
            raise ValueError(f"column {self.header!r}: decimals must be 0 to {MAX_DECIMALS}")


@dataclass(frozen=True)
class Row:
    """A row of a table: its name and one value for each column.

    Attributes:
        name: Text of the row header. Not empty.
        values: The value of each column: a number (an `int`, a `float`, a `Decimal` or a NumPy
            number; its decimals are the column's), a text for a column of texts, `None` when the
            source has no value (not zero; `web.marts.none_if_missing` turns a missing value of a
            mart into it), or `NOT_COMPUTABLE` when the result has no input.
        total: Whether the row is a total, which the table sets over a double rule.
        keys: The choice of each control of the page that the row belongs to, by the name of the
            control: `{"annee": 2024}` for a row of the year 2024. The page then shows the row only
            when the reader has chosen that value, or the value that keeps every row
            (`Filter.unfiltered`), the same test as the file of the download. A table has keys on
            each row or on none; the total of the rows of one year has that year as its key, and
            the unfiltered value of each other control: `{"annee": 2024, "famille": "tous"}`. A
            NumPy number is written as a plain number.
    """

    name: str
    values: tuple[Value, ...]
    total: bool = False
    keys: Mapping[str, str | float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "keys", _plain_keys(self.keys))


FIRST_ROWS = 10
"""The number of rows that a table shows before its button « Afficher les n autres lignes ».

A table of more rows opens on its first rows, so it starts with the newest year; a shorter table
of years starts with the oldest, as its chart does.
"""


def years_in_order(rows: Iterable[Row]) -> tuple[Row, ...]:
    """Return the rows of a table of years in the order that `FIRST_ROWS` gives.

    Args:
        rows: One row for each year, the oldest first.
    """
    oldest_first = tuple(rows)
    return oldest_first[::-1] if len(oldest_first) > FIRST_ROWS else oldest_first


@dataclass(frozen=True)
class Table:
    """A table of numbers. A page gives numbers and decimals; the writer sets their form.

    Its caption is a real `caption`. The table that a chart draws under it has none of its own; a
    table that stands alone has one, and the site numbers it « Tableau N ». See `Chart.table`.

    A series that covers years of its own (a programming law) is a row with its years in a column of
    texts, not a column for each year, because a screen reader reads each empty cell of a grid.

    Attributes:
        header: Text of the header of the column of the row names.
        columns: The other columns.
        rows: The rows.
        caption: Text of the caption, without the number; None for a table under its chart.
        broken: The break of the series: a line goes across the table between the row of the year
            before it and the row of its year, both named by their year. The table of a chart, with
            no caption, takes the one of its drawing.
        first: The number of rows shown before the button that shows the others. With JavaScript
            only: without it, every row shows.
        row_name: What a row is, in the singular, for the status text after a choice
            (« Tableau 1, Agriculture, 2025 : 4 programmes »). The plural takes an « s », except
            after s, x or z (« 12 mois »).

    Raises:
        ValueError: If `first` is under 1, a name, a header or a text is not a non-empty `str` (a
            `pandas.NA` stops the build), a row has not one value for each column, a column of
            numbers holds a text or the reverse, or a number is not finite (NaN and the infinities
            stop the build, and a missing value is None), or only some rows have `keys`.
    """

    header: str
    columns: tuple[Column, ...]
    rows: tuple[Row, ...]
    caption: str | None = None
    broken: Break | None = None
    first: int = FIRST_ROWS
    row_name: str = "ligne"

    def __post_init__(self) -> None:
        if not (self.columns and self.rows):
            raise ValueError("a table has at least one column and one row")
        if self.first < 1:
            raise ValueError(f"table {self.header!r}: it shows at least one row before its button")
        _check_text("the name of a row", self.row_name)
        _check_text("the header of the row names", self.header)
        if len({bool(row.keys) for row in self.rows}) > 1:
            raise ValueError(
                f"table {self.header!r}: some rows have `keys` and some have none: give them to "
                "each or to none"
            )
        for place, row in enumerate(self.rows, 1):
            _check_text(f"the name of row {place}", row.name)
            if len(row.values) != len(self.columns):
                raise ValueError(f"row {row.name!r}: {len(row.values)} values for the columns")
            for column, value in zip(self.columns, row.values, strict=True):
                _check_value(row.name, column, value)


def _check_text(what: str, text: object) -> None:
    """Raise `ValueError` if `text` is not a non-empty `str`: a missing name would be published."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"{what} must be a non-empty text, not {text!r}")


def _check_value(row: str, column: Column, value: Value) -> None:
    """Raise `ValueError` if a value does not fit its column."""
    if value is None or value is NOT_COMPUTABLE:
        return
    where = f"row {row!r}, column {column.header!r}"
    if column.decimals is None:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"{where}: a column of texts holds {value!r}; give None for a missing value"
            )
    elif isinstance(value, bool) or not isinstance(value, Real | Decimal):
        raise ValueError(
            f"{where}: a column of numbers holds {value!r}; give None for a missing value"
        )
    elif not math.isfinite(value):
        raise ValueError(f"{where}: {value!r} is not a number; give None for a missing value")


@dataclass(frozen=True)
class Fact:
    """A name and its value, for example « Dernière année » and « 2025 »."""

    name: str
    value: str

    def __post_init__(self) -> None:
        _check_text("the name of a fact", self.name)
        _check_text(f"the value of the fact {self.name!r}", self.value)


@dataclass(frozen=True)
class Entry:
    """One item of a list of findings: what it is about, its few figures and where they come from.

    Attributes:
        period: The years of the item (« 2019 à 2022 »), which start its heading.
        title: What the item is about.
        figures: The figures, each with its name and its unit.
        links: Where the reader finds the detail and the files.
        note: What the figures alone do not say.
        years: Each year that the period covers. The search of the lists reads them, because a
            period names only its two ends. Empty when the period names every year.
    """

    period: str
    title: str
    figures: tuple[Fact, ...]
    links: Paragraph
    note: Paragraph | None = None
    years: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        _check_text("the period of an entry", self.period)
        _check_text(f"the title of the entry of {self.period}", self.title)


@dataclass(frozen=True)
class Entries:
    """A list of findings in the order that the page gives.

    A `Table` holds no link, and one with a long name, four figures and links scrolls sideways on a
    phone. Each entry of this list wraps instead.

    Attributes:
        entries: The findings, the ones that a reader looks for first at the start.
        first: The number of entries that the script shows first, with a button for the others.
            The page holds them all, so without the script and on paper each one is shown. None
            shows all.
        apart: Whether the list is outside the count of the other lists of the page (the anomalies
            of the source files, which are not findings on the budget).
    """

    entries: tuple[Entry, ...]
    first: int | None = None
    apart: bool = False


@dataclass(frozen=True)
class Fold:
    """One line that a reader opens to read what is under it.

    It keeps a page of many short texts or of a long table short on the screen. The line is a
    sentence that is true and useful alone, because a reader of the closed page reads only that.

    Attributes:
        line: The sentence always shown.
        blocks: What the reader opens. On paper they are all shown. A chart or a table in it has its
            number in the reading order of the page, as any other, and a link to it opens the fold.
        open_on_paper: False for a fold that stays closed on paper, as the folds of a list of
            more than a hundred entries, whose text would fill the sheets.
        id: The id of the section whose content the fold takes, so that a link to that section
            still leads to it and opens the fold. None for a fold that takes the place of none.
    """

    line: str
    blocks: "tuple[Block, ...]"
    open_on_paper: bool = True
    id: str | None = None

    def __post_init__(self) -> None:
        _check_text("the line of a fold", self.line)


BEFORE_COMPARING_MOST = 3
"""The most questions in the block « Avant de comparer »: more is a list that nobody reads."""


@dataclass(frozen=True)
class Caveat:
    """One question of the block « Avant de comparer », with the text that answers it.

    Attributes:
        question: The question, a whole sentence that a reader may ask of the chart above.
        answer: The paragraphs and links that answer it.

    Raises:
        ValueError: If the question is empty or the answer holds nothing.
    """

    question: str
    answer: tuple[Paragraph | LinkLine, ...]

    def __post_init__(self) -> None:
        _check_text("the question of a caveat", self.question)
        if not self.answer:
            raise ValueError(f"the question {self.question!r} has no answer")


@dataclass(frozen=True)
class BeforeComparing:
    """The caveats that change how the chart above reads.

    The block stands where the page puts it, and only once: before the first section, at the end of
    a section or in `Content.closing`. Other caveats, long tables and definitions go in a `Fold`. A
    page with no chart has none.

    Attributes:
        caveats: One to `BEFORE_COMPARING_MOST` questions.

    Raises:
        ValueError: If there is no question or more than `BEFORE_COMPARING_MOST`.
    """

    caveats: tuple[Caveat, ...]

    def __post_init__(self) -> None:
        if not 1 <= len(self.caveats) <= BEFORE_COMPARING_MOST:
            raise ValueError(
                f"« Avant de comparer » holds 1 to {BEFORE_COMPARING_MOST} questions, "
                f"not {len(self.caveats)}"
            )


@dataclass(frozen=True)
class ChartRow:
    """Charts of one question, side by side on a wide screen and one under the other on a phone.

    The charts draw the same unit on the same scale, so a reader compares their bars by eye. Each
    keeps its title, its figure, its reading and its link to the table.

    Attributes:
        charts: Two or three charts.

    Raises:
        ValueError: If there are fewer than two or more than three charts.
    """

    charts: tuple[Chart, ...]

    def __post_init__(self) -> None:
        if not 2 <= len(self.charts) <= 3:
            raise ValueError(f"a row holds 2 or 3 charts, not {len(self.charts)}")


Block = (
    Paragraph | Question | LinkLine | Chart | Table | Entries | Fold | BeforeComparing | ChartRow
)


@dataclass(frozen=True, init=False)
class KeyPoint:
    """One sentence of the list « Ce qu’il faut retenir », with a citation of an exhibit.

    The citation is what proves the sentence, and it carries the number of the exhibit, so a point
    never writes one by hand.

    Raises:
        ValueError: If the sentence has no `Cite`.
    """

    parts: tuple[Inline, ...]

    def __init__(self, *parts: Inline) -> None:
        if not any(isinstance(part, Cite) for part in parts):
            raise ValueError("a key point cites an exhibit of the page, which proves its sentence")
        object.__setattr__(self, "parts", parts)


@dataclass(frozen=True)
class KeyFigure:
    """A number with its unit, then the sentence that starts with its subject.

    The page gives the number, its decimals and its unit; the site sets the number in the form of
    the site (`web.typography.number`) and keeps it with its unit on one line.

    Attributes:
        value: A finite number.
        decimals: The number of decimals shown.
        unit: The text after the number, for example `% du PIB` or `Md€`. Not empty.
        sentence: The sentence, which starts with its subject: « La dette publique ... ».

    Raises:
        ValueError: If the value is not a finite number (a figure with no value is left out, not
            given as `None`), the decimals are out of range, the unit is empty or the sentence has
            no part.
    """

    value: SupportsFloat
    decimals: int
    unit: str
    sentence: Paragraph

    def __post_init__(self) -> None:
        value = self.value
        if (
            isinstance(value, bool)
            or not isinstance(value, Real | Decimal)
            or not math.isfinite(value)
        ):
            raise ValueError(
                f"a key figure is a finite number, not {value!r}; a figure with no value is not a "
                "key figure: leave it out"
            )
        if not isinstance(self.unit, str) or not self.unit.strip():
            raise ValueError(f"the unit of the key figure {value!r} must be a non-empty text")
        if not 0 <= self.decimals <= MAX_DECIMALS:
            raise ValueError(f"the key figure {value!r}: decimals must be 0 to {MAX_DECIMALS}")
        if not self.sentence.parts:
            raise ValueError(f"the key figure of {self.unit!r} has no sentence")


@dataclass(frozen=True)
class Section:
    """A part of a page under its own heading.

    Attributes:
        heading: Text of the second-level heading.
        blocks: The content of the section.
    """

    heading: str
    blocks: tuple[Block, ...]


@dataclass(frozen=True)
class Mark:
    """One shape of a small drawing.

    Attributes:
        look: The classes that give its form and its colour in `style.css`, never a colour.
        path: Its outline, in the units of the drawing (the `d` of an SVG path).
    """

    look: str
    path: str


@dataclass(frozen=True)
class SmallChart:
    """A small drawing on the folder of a page: no axis, no script, hidden from screen readers.

    `web.small_chart` makes it: a page writes no mark and no note.

    Attributes:
        name: What it draws, over it.
        notes: The sentences under it: its unit, its years and its accounting system, then what each
            of its signs means (a break, a forecast).
        marks: Its shapes, the first one behind.
        last: Its last figure with its unit and its year, or "" when the answer beside it says it.
    """

    name: str
    notes: tuple[str, ...]
    marks: tuple[Mark, ...]
    last: str = ""

    def __post_init__(self) -> None:
        _check_text("the name of a small drawing", self.name)


@dataclass(frozen=True)
class Summary:
    """What a page tells on its folder, before a reader opens it.

    The home page shows it, and so does the end of the page before. The page makes it in its own
    content, from the values that it shows, so that the two never differ.

    Attributes:
        answer: The answer to the question of the page, with its last figures, the sign of each in
            words, and the accounting system that they come from.
        drawings: One to three small drawings (`web.small_chart`), or none.
        counts: Names with their counts, for a page whose answer is a list and not a series.
        exhibits: The charts or the tables of the page whose tables give the values of the
            drawings, to link each of these tables.

    Raises:
        ValueError: If there are more than three drawings, or drawings and no exhibit.
    """

    answer: str
    drawings: tuple[SmallChart, ...] = ()
    counts: tuple[Fact, ...] = ()
    exhibits: tuple[Chart | Table, ...] = ()

    def __post_init__(self) -> None:
        _check_text("the answer of a summary", self.answer)
        if len(self.drawings) > 3:
            raise ValueError("a summary has at most three small drawings")
        if self.drawings and not self.exhibits:
            raise ValueError(
                "a summary with drawings names the charts or the tables of its page that hold "
                "their values (`exhibits`)"
            )


@dataclass(frozen=True)
class Content:
    """What a page shows under its first-level heading.

    Attributes:
        question: The question that the page answers, set directly under the heading, before the
            key points. Give it here: no block of the page holds one.
        blocks: The content before the first section.
        sections: The sections, each with its heading.
        closing: The content after the last section.
        key_points: The sentences of « Ce qu’il faut retenir », at the top of the page.
        key_figures: The numbers that the page shows first, after its question.
        facts: The name and value pairs beside the key points, for example the last year.
        downloads: The files that a reader can take, one for each set of rows that the page shows.
            The build refuses a download on a page with no block « Sources et méthode », which
            gives the credit lines, and a page with a chart or a table, a block of sources and no
            download.
        summary: What the folder of the page tells on the home page and at the end of the page
            before it. With None, the folder shows the question alone; the build sets None when a
            mart of the page is not published.
    """

    blocks: tuple[Block, ...] = ()
    sections: tuple[Section, ...] = ()
    closing: tuple[Block, ...] = ()
    key_points: tuple[KeyPoint, ...] = ()
    key_figures: tuple[KeyFigure, ...] = ()
    facts: tuple[Fact, ...] = ()
    question: Question | None = None
    downloads: tuple[Download, ...] = ()
    summary: Summary | None = None

    def __post_init__(self) -> None:
        held = (block for section in self.sections for block in section.blocks)
        if any(isinstance(block, Question) for block in (*self.blocks, *held, *self.closing)):
            raise ValueError("give the question in `Content.question`, not in a block of the page")


@dataclass(frozen=True)
class MartRef:
    """A mart that a page reads.

    Attributes:
        dataset: Name of the dataset, one of `core.publish.hub.DATASET_NAMES`.
        table: Name of the table.
        columns: Each column that the page reads. The page gets these columns and no other, so a
            column that is missing here fails on the first build and not only after a change of
            the published file.
    """

    dataset: str
    table: str
    columns: tuple[str, ...]


type Marts = Mapping[MartRef, Mart | None]
"""The marts of a page by their reference; None for a mart that is not published yet."""


class PageFunction(Protocol):
    """The function of a page module that makes the content of the page."""

    def __call__(self, marts: Marts, /) -> Content:
        """Return the content of the page.

        A page names its marts in `Page.marts`, one `MartRef` for each: the dataset, the table
        and the columns that the page reads. The build (`web.build`) reads them and calls this
        function with them, so a page never calls the loader. A page that reads no mart names
        none and gets an empty mapping.

        A part of the page that reads marts takes its blocks from `web.marts.mart_blocks`, which
        writes the message of a mart that is not published yet in place of that part only.

        Args:
            marts: The marts that the page names.
        """


class MethodPage(Enum):
    """A method page of `docs/` that the block « Sources et méthode » of a page links.

    The value is the name of the file of `docs/` without its extension, and the text of the link.
    `tests/test_site_sources.py` fails when a file is missing, so a link of the site never leads
    to a page that does not exist.
    """

    COMMON_RULES = ("tests_common_rules", "Règles communes des trois tests")
    VOTE_AND_EXECUTION = ("test_1_vote_and_execution", "Test 1 : vote et exécution")
    VOTED_BUDGET = ("test_2_voted_budget", "Test 2 : le budget voté")
    EXECUTION = ("test_3_execution", "Test 3 : l’exécution")
    HIGHLIGHTS = ("highlights_rules", "Écarts marquants : règles et seuils")

    @property
    def stem(self) -> str:
        """The name of the file of `docs/`, without its extension."""
        return self.value[0]

    @property
    def label(self) -> str:
        """The text of the link."""
        return self.value[1]


@dataclass(frozen=True)
class Page:
    """One page of the site.

    The menu and the home page read the path and the title without the marts.

    Attributes:
        path: File name of the page, in ASCII, for example `index.html`.
        title: The name of the page: its text in the tabs, in the links of the other pages and in
            the `<title>` element, so a page has no name that the site does not show.
        content: The function that makes the content of the page from its marts.
        marts: The marts that the page reads.
        heading: Text of the first-level heading (the title when `None`). A page of a project has
            its question here.
        method: The method page that the block « Sources et méthode » links. A page that names
            marts must set it (the build refuses a page that does not): there is no default, so
            that the page of a test cannot link the common rules by omission.
        folder: The key of the colour of the page as a folder, a key of `web.theme.FOLDERS`. A
            page of a project must have one (`Project`).
        description: What another site shows under the title of a link of the page
            (`web.share`): one sentence that stays true when the data change. Set it on a page
            that has no question, and on a page under construction, whose question alone would
            promise data that it does not show; without it, the question is the description.
    """

    path: str
    title: str
    content: PageFunction
    marts: tuple[MartRef, ...] = ()
    heading: str | None = None
    method: MethodPage | None = None
    folder: str | None = None
    description: str | None = None


@dataclass(frozen=True)
class Project:
    """A project of the site: its name and its pages, in the order of its tabs.

    This list is the one place that says which pages the project has and in which order: the tabs
    and their numbers, the browser title, the header link, the home page and the folder of the next
    page all read it, so a page added here shows everywhere with no other change.

    Attributes:
        name: The name of the project, in the header and after the name of a page in the browser
            title. It differs from the name of its first page.
        pages: The pages, in order. Each has its question in `Page.heading` and names its folder
            colour in `Page.folder`, a key of `web.theme.FOLDERS` that no other page of the
            project has.
        about: What the project is about, one sentence under its name on the home page.

    Raises:
        ValueError: If the project has no page, or a page has no heading (its question), no folder
            key, a key that `web.theme.FOLDERS` does not hold, or the key of another page of the
            project.
    """

    name: str
    pages: tuple[Page, ...]
    about: str = ""

    def __post_init__(self) -> None:
        if not self.pages:
            raise ValueError(f"the project {self.name!r} has no page")
        taken: dict[str, Page] = {}
        for page in self.pages:
            if page.heading is None:
                raise ValueError(
                    f"the page {page.path!r} of the project {self.name!r} has no heading: "
                    "set `Page.heading` to its question"
                )
            if page.folder is None:
                raise ValueError(
                    f"the page {page.path!r} of the project {self.name!r} has no folder key: "
                    "set `Page.folder` to a key of `web.theme.FOLDERS`"
                )
            if page.folder not in theme.FOLDERS:
                raise ValueError(
                    f"the page {page.path!r} has the folder key {page.folder!r}, which "
                    f"`web.theme.FOLDERS` does not hold ({', '.join(theme.FOLDERS)})"
                )
            if page.folder in taken:
                raise ValueError(
                    f"the pages {taken[page.folder].path!r} and {page.path!r} have the same "
                    f"folder key {page.folder!r}: a folder colour names one page"
                )
            taken[page.folder] = page


@dataclass(frozen=True)
class Site:
    """The pages of the site and their place in the header.

    Attributes:
        home: The home page, which the site name links on each page. The header leaves it out.
        menu: The entries of the header in order: a page, or a project with its pages.
    """

    home: Page
    menu: tuple[Page | Project, ...]

    @property
    def projects(self) -> tuple[Project, ...]:
        """The projects of the menu, in order."""
        return tuple(entry for entry in self.menu if isinstance(entry, Project))

    @property
    def pages(self) -> tuple[Page, ...]:
        """The home page, then each page of the menu in the order of the menu."""
        in_menu = (
            page
            for entry in self.menu
            for page in (entry.pages if isinstance(entry, Project) else (entry,))
        )
        return (self.home, *in_menu)

    def project_of(self, page: Page) -> Project | None:
        """Return the project that holds the page, or `None` for a page outside any project."""
        return next((project for project in self.projects if page in project.pages), None)

    def document_title(self, page: Page) -> str:
        """Return the text of the `<title>` element of a page.

        « Vue d’ensemble – Finances publiques – Argent public » for a page of a project,
        « Sécurité – Argent public » for another page, and the name of the site for the home page.
        """
        if page == self.home:
            return page.title
        project = self.project_of(page)
        names = [page.title, *([project.name] if project else []), SITE_NAME]
        return " – ".join(names)
