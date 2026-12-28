import altair as alt
import pytest
from altair.typing import ChartType

from web.charts import chart, chosen, five_years
from web.model import Option, Select

YEAR = Select("annee", "Année", (Option(2023, "2023"), Option(2024, "2024")), chosen=2024)
TAX = Select("impot", "Impôt", (Option("tva", "TVA"), Option("ir", "Revenu")), chosen="tva")


def test_titles_are_set_in_french_and_fields_rows_expressions_and_urls_are_not() -> None:
    row = {"l'impôt": "Solde de l'État", "title": "l'an 1"}
    bars = (
        alt.Chart(alt.Data(values=[row]), title="Et l'État ?")
        .mark_bar(href="https://x.test/l'a")
        .encode(
            x=alt.X("l'impôt:N", title=["Montant :", "3 %"]),
            y=alt.Y("count()", axis=alt.Axis(labelExpr="datum.label + ' €'")),
        )
        .transform_filter('datum.title != "l\'an 2"')
    )

    spec = chart("solde", "Le solde", bars).spec

    assert spec["title"] == "Et l\u2019État\u202f?"
    assert spec["encoding"]["x"]["title"] == ["Montant\u00a0:", "3\u202f%"]
    assert spec["encoding"]["x"]["field"] == "l'impôt"
    assert spec["data"] == {"values": [row]}
    assert spec["encoding"]["y"]["axis"]["labelExpr"] == "datum.label + ' €'"
    assert spec["transform"] == [{"filter": 'datum.title != "l\'an 2"'}]
    assert spec["mark"]["href"] == "https://x.test/l'a"


def test_a_chart_gives_the_french_form_of_each_field_name_and_value_that_it_can_show() -> None:
    rows = alt.Data(values=[{"l'impôt": "Qui paie ?", "part": 3}, {"l'impôt": "TVA", "part": 4}])

    block = chart("impots", "Impôts", alt.Chart(rows).mark_bar().encode(x="part:Q"))

    assert block.texts == {"l'impôt": "l\u2019impôt", "Qui paie ?": "Qui paie\u202f?"}


@pytest.mark.parametrize(
    ("control", "expected"),
    [(YEAR, "(datum.valeur === toNumber(annee))"), (TAX, "(datum.valeur === toString(impot))")],
    ids=["numbers", "texts"],
)
def test_a_filter_compares_the_value_of_a_control_in_the_type_of_its_options(
    control: Select, expected: str
) -> None:
    assert str(alt.datum.valeur == chosen(control)) == expected


def test_the_parameter_of_a_control_comes_with_those_that_the_chart_already_has() -> None:
    bars = alt.Chart(alt.Data(values=[])).mark_bar().add_params(alt.param(name="seuil", value=3))

    params = chart("impots", "Impôts", bars, (YEAR,)).spec["params"]

    assert params == [
        {"name": "annee", "value": "2024", "bind": {"element": "#filtre-annee"}},
        {"name": "seuil", "value": 3},
    ]


def test_a_chart_that_brings_its_own_embed_options_is_refused() -> None:
    bars = alt.Chart(
        alt.Data(values=[]), usermeta={"embedOptions": {"formatLocale": "en-US"}}
    ).mark_bar()

    with pytest.raises(ValueError, match="chart impots: a page gives no embed option"):
        chart("impots", "Impôts", bars)


FAR = alt.UrlData(url="https://x.test/rows.csv")
NEAR = alt.Chart(alt.Data(values=[{"code": 1, "part": 3}])).mark_bar().encode(x="part:Q")


@pytest.mark.parametrize(
    "spec",
    [
        alt.Chart(FAR).mark_bar(),
        NEAR.transform_lookup("code", from_=alt.LookupData(FAR, "code", ["nom"])).facet("code:N"),
    ],
    ids=["chart", "lookup-in-a-facet"],
)
def test_a_chart_with_data_from_a_url_is_refused(spec: ChartType) -> None:
    with pytest.raises(ValueError, match=r"no data from a URL \(https://x\.test/rows\.csv\)"):
        chart("impots", "Impôts", spec)


def test_the_menu_has_the_vega_editor_only_when_the_chart_reads_no_control() -> None:
    menus = [chart("a", "A", NEAR, controls).options["actions"] for controls in ((), (YEAR,))]

    assert [menu["editor"] for menu in menus] == [True, False]


@pytest.mark.parametrize(
    ("name", "options", "message"),
    [
        ("année", (Option(1, "1"),), "ASCII identifier"),
        ("type-impot", (Option(1, "1"),), "ASCII identifier"),
        ("impot", (Option(2, "2"),), "1 is not one of its options"),
        ("impot", (Option(1, "1"), Option("tous", "Tous")), "mix texts and numbers"),
    ],
    ids=["accent", "hyphen", "choice-outside-the-options", "texts-and-numbers"],
)
def test_a_control_that_a_chart_could_not_read_is_refused(
    name: str, options: tuple[Option, ...], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        Select(name, "Libellé", options, chosen=1)


def test_five_years_hold_both_ends_and_are_distinct() -> None:
    assert five_years(1978, 2025) == [1978, 1990, 2002, 2013, 2025]
    assert five_years(2000, 2001) == [2000, 2001]
