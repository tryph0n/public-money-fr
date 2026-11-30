import json
from decimal import Decimal
from pathlib import Path

import pytest

from core.parse.records import RecordsError, read_records

FIXTURE = Path(__file__).parent / "fixtures" / "records" / "lfi-2019-voted.json"
AMOUNTS = ("ae_lfi_2019", "cp_lfi_2019")
CODES = ("code_programme", "code_titre")


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "records.json"
    path.write_text(text, encoding="utf-8")
    return path


def test_voted_2019_records_give_text_codes_exact_amounts_and_no_amount_for_null() -> None:
    table = read_records(FIXTURE, "lfi-2019-voted", amount_fields=AMOUNTS, code_fields=CODES)
    assert table["code_programme"].tolist() == ["842", "731", "423", "104", "104", "218"]
    assert table["ae_lfi_2019"].tolist() == [
        Decimal(283330563),
        Decimal(0),
        None,
        Decimal(238505207),
        Decimal(985975),
        Decimal(2200975),
    ]
    assert all(isinstance(value, Decimal) for value in table["cp_lfi_2019"])
    assert "type_de_budget_hors_budgets_annexes" in table.columns


def test_voted_2023_shape_gives_code_200_and_exact_amount(tmp_path: Path) -> None:
    record = {"programme": 200.0, "code_titre": 4.0, "ae_hors_t2_plf_2023": 679000000.0}
    table = read_records(
        write(tmp_path, json.dumps([record])),
        "plf-2023-voted",
        amount_fields=("ae_hors_t2_plf_2023",),
        code_fields=("programme", "code_titre"),
    )
    assert table.loc[0, "programme"] == "200"
    assert table.loc[0, "code_titre"] == "4"
    assert table.loc[0, "ae_hors_t2_plf_2023"] == Decimal(679000000)


def test_text_amount_is_parsed_and_leading_zero_code_is_kept(tmp_path: Path) -> None:
    path = write(tmp_path, '[{"code": "07", "amount": "1 000,5"}]')
    table = read_records(path, "s", amount_fields=("amount",), code_fields=("code",))
    assert table.loc[0, "code"] == "07"
    assert table.loc[0, "amount"] == Decimal("1000.5")


@pytest.mark.parametrize(
    ("text", "field"),
    [
        ('[{"a": 1}, {"a": 2, "montant": 1.27055E+11}]', "montant"),
        ('[{"a": 1, "montant": 1e5}]', "montant"),
        ('[{"montant": "1,27055E+11"}]', "montant"),
        ('[{"montant": "-"}]', "montant"),
        ('[{"a": 1, "montant": {"lat": 1e-5}}]', "montant"),
        ('[{"montant": [1.5E+3]}]', "montant"),
        ('[{"montant": true}]', "montant"),
    ],
)
def test_inexact_amount_fails_with_source_record_and_field(
    tmp_path: Path, text: str, field: str
) -> None:
    with pytest.raises(RecordsError, match=rf"my-source: record \d, field '{field}'"):
        read_records(
            write(tmp_path, text), "my-source", amount_fields=(field,), code_fields=(field,)
        )
