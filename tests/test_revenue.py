from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.decoding import read_table
from core.parse.numbers import AmountError
from core.tables.revenue import (
    CHANGES_2023,
    CHANGES_2024,
    CHANGES_2025,
    FILE_2023,
    FILE_2024,
    FILE_2025,
    SHAPE_2023,
    SHAPE_2025,
    SOURCE_2023,
    SOURCE_2024,
    SOURCE_2025,
    RevenueShape,
    builders,
    parse_revenue_2024,
    parse_revenue_shape,
)
from core.tables.schemas import KEYS
from core.tables.writer import validate_table

FIXTURES = Path(__file__).parent / "fixtures" / "decoding"
FIXTURE = FIXTURES / FILE_2024
FIXTURE_2023 = FIXTURES / FILE_2023
FIXTURE_2025 = FIXTURES / FILE_2025
NBSP = " "
HEADER = (
    "Niveau hiérarchique de la ligne,Catégorie,Section,Ligne de prévision,Ligne d'exécution,"
    "LFI,LFR/LFG,Total des prévisions,Total des recouvrements,Total des recettes**\n"
)
HEADER_2023 = (
    "Categorie;Section;Ligne_prevision;Ligne_d'execution;LFI;LFR;Total_prevision;"
    "Total_recouvrement\n"
)
HEADER_2025 = "Categorie;Section;Ligne_de_prevision;Ligne_d'execution;Total_des_recouvrements\n"


def rows_of(text: str) -> pd.DataFrame:
    return parse_revenue_2024(read_table((HEADER + text).encode()))


def test_validate_table_accepts_the_stage_collected_gross() -> None:
    frame = rows_of("1,Recettes fiscales,S,1101 - A,110101 - B,0,0,0,5,0\n")
    assert "collected_gross" in set(frame["stage"])
    validate_table(frame, "state_revenue_lines")


def test_each_rule_of_the_2024_load() -> None:
    frame = rows_of(
        "0,Recettes fiscales,S,1101 - Impôt,,100,-10,90,0,0\n"
        f'1,Recettes fiscales,S,1101 - Impôt,110101 - Créances{NBSP},0,0,0,"7,5",0\n'
        '3,Recettes fiscales,S (total),Total (total),Sans code (total),100,-10,90,"8,5","6,25"\n'
    )
    assert len(frame) == 12
    by_row = {(row.hierarchy_level, row.stage): row.amount_eur for row in frame.itertuples()}
    assert by_row[(0, "voted")] == 100
    assert by_row[(0, "amending_laws")] == -10
    assert by_row[(1, "collected_gross")] == 7.5
    assert by_row[(3, "collected")] == 6.25
    assert not any(stage == "total" for _, stage in by_row)
    labels = frame.drop_duplicates("hierarchy_level").set_index("hierarchy_level")
    assert labels.loc[0, "line_label"] == "1101 - Impôt"
    assert labels.loc[1, "line_label"] == "110101 - Créances"
    assert labels.loc[3, "line_label"] == "Sans code (total)"
    assert labels.loc[0, "line_code"] == "1101"
    assert labels.loc[1, "line_code"] == "110101"
    assert pd.isna(labels.loc[3, "line_code"])
    assert set(frame["budget_part"]) == {"BG"}
    assert set(frame["year"]) == {2024}
    assert set(frame["category"]) == {"Recettes fiscales"}


def test_the_fixture_gives_one_row_for_each_row_and_stage_with_a_unique_key() -> None:
    frame = parse_revenue_2024(read_table(FIXTURE))
    assert len(frame) == 4 * len(read_table(FIXTURE))
    validate_table(frame, "state_revenue_lines")
    assert not frame.duplicated(subset=list(KEYS["state_revenue_lines"])).any()


def rows_2023(text: str) -> pd.DataFrame:
    return parse_revenue_shape(read_table((HEADER_2023 + text).encode()), SHAPE_2023)


def rows_2025(text: str) -> pd.DataFrame:
    return parse_revenue_shape(read_table((HEADER_2025 + text).encode()), SHAPE_2025)


def test_each_rule_of_the_2023_load() -> None:
    frame = rows_2023(
        "Recettes fiscales;S;1101 - Impôt;0;100;-10;90;0\n"
        f"Recettes fiscales;S;1101 - Impôt;110101 - Créances{NBSP} ;0;0;0;7,5\n"
        "Fonds de concours;0;0;0;5;0;5;0\n"
    )
    assert len(frame) == 9
    assert frame["hierarchy_level"].isna().all()
    assert set(frame["year"]) == {2023}
    assert set(frame["budget_part"]) == {"BG"}
    assert set(frame["stage"]) == {"voted", "amending_laws", "collected_gross"}
    by_row = {(row.line_label, row.stage): row.amount_eur for row in frame.itertuples()}
    assert by_row[("1101 - Impôt", "voted")] == 100
    assert by_row[("1101 - Impôt", "amending_laws")] == -10
    assert by_row[("110101 - Créances", "collected_gross")] == Decimal("7.5")
    assert by_row[("0", "voted")] == 5
    codes = frame.drop_duplicates("line_label").set_index("line_label")["line_code"]
    assert codes["110101 - Créances"] == "110101"
    assert pd.isna(codes["0"])


def test_a_cell_in_scientific_notation_is_loaded_with_the_value_it_shows() -> None:
    frame = rows_2023("Prélèvements;S;3101 - A;0;0;-2,6931E+10;0;1,728E+11\n")
    by_stage = {row.stage: row.amount_eur for row in frame.itertuples()}
    assert by_stage["amending_laws"] == -26_931_000_000
    assert by_stage["collected_gross"] == 172_800_000_000


def test_a_dash_cell_of_2025_gives_no_row_and_another_text_stops_the_load() -> None:
    frame = rows_2025(
        "Recettes fiscales;S;1799 - A;179901 - B;12,5\n"
        f"Recettes fiscales;S;1799 - A;Remb;  {NBSP}-{NBSP} \n"
    )
    assert list(frame["line_label"]) == ["179901 - B"]
    assert list(frame["stage"]) == ["collected_gross"]
    with pytest.raises(AmountError, match="n/a"):
        rows_2025("Recettes fiscales;S;1799 - A;179901 - B;n/a\n")
    with pytest.raises(AmountError, match="Not an amount"):
        parse_revenue_shape(
            read_table((HEADER_2023 + "Recettes fiscales;S;1101 - A;0;-;0;0;5\n").encode()),
            SHAPE_2023,
        )


@pytest.mark.parametrize(
    ("fixture", "shape", "expected_rows"),
    [(FIXTURE_2023, SHAPE_2023, 30), (FIXTURE_2025, SHAPE_2025, 3)],
)
def test_the_fixtures_give_unique_valid_rows(
    fixture: Path, shape: RevenueShape, expected_rows: int
) -> None:
    frame = parse_revenue_shape(read_table(fixture), shape)
    assert len(frame) == expected_rows
    validate_table(frame, "state_revenue_lines")
    assert not frame.duplicated(subset=list(KEYS["state_revenue_lines"])).any()


def test_the_builder_declares_the_change_notes_and_gives_the_rows() -> None:
    (builder,) = builders()
    assert builder.source_ids == (SOURCE_2023, SOURCE_2024, SOURCE_2025)
    assert builder.changes == {
        SOURCE_2023: CHANGES_2023,
        SOURCE_2024: CHANGES_2024,
        SOURCE_2025: CHANGES_2025,
    }
    frame = builder.build(
        {SOURCE_2023: [FIXTURE_2023], SOURCE_2024: [FIXTURE], SOURCE_2025: [FIXTURE_2025]}, {}
    )
    assert set(frame["source_id"]) == {SOURCE_2023, SOURCE_2024, SOURCE_2025}


@pytest.mark.parametrize(
    ("source_id", "name", "header", "row", "line", "column", "value"),
    [
        (
            SOURCE_2023,
            FILE_2023,
            HEADER_2023,
            "Prélèvements;S;3101 - A;0;x1;0;0;5\n",
            3,
            "LFI",
            "x1",
        ),
        (
            SOURCE_2023,
            FILE_2023,
            HEADER_2023,
            "Prélèvements;S;3101 - A;0;1,234;0;0;5\n",
            3,
            "LFI",
            "1.234",
        ),
        (
            SOURCE_2024,
            FILE_2024,
            HEADER,
            "3,Recettes fiscales,S,3101 - A,3101 - A,0,0,0,x1,0\n",
            3,
            "Total des recouvrements",
            "x1",
        ),
        (
            SOURCE_2024,
            FILE_2024,
            HEADER,
            '3,Recettes fiscales,S,3101 - A,3101 - A,0,0,0,"7,555",0\n',
            3,
            "Total des recouvrements",
            "7.555",
        ),
        (
            SOURCE_2025,
            FILE_2025,
            HEADER_2025,
            "Recettes fiscales;S;3101 - A;310101 - B;x1\n",
            3,
            "Total_des_recouvrements",
            "x1",
        ),
    ],
    ids=["2023", "2023-three-decimals", "2024", "2024-three-decimals", "2025"],
)
def test_a_bad_amount_stops_the_build_and_names_the_file_the_line_and_the_column(
    tmp_path: Path,
    source_id: str,
    name: str,
    header: str,
    row: str,
    line: int,
    column: str,
    value: str,
) -> None:
    ok = {SOURCE_2023: FIXTURE_2023, SOURCE_2024: FIXTURE, SOURCE_2025: FIXTURE_2025}
    files = {key: [path] for key, path in ok.items()}
    bad = tmp_path / name
    bad.write_text(header + "\n" + row, encoding="utf-8")
    files[source_id] = [bad]
    (builder,) = builders()
    with pytest.raises(ValueError, match=f"^{name}: line {line}, column '{column}': .*{value}"):
        builder.build(files, {})
