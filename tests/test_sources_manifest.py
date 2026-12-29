import datetime
import re
from pathlib import Path
from urllib.parse import urlparse

import pytest
import yaml

from core.sources.manifest import (
    MANIFEST_DIR,
    ManifestError,
    load_manifest,
    load_source,
    manual_file_name,
)

VALID = {
    "id": "demo",
    "title": "Demo",
    "producer": "Someone",
    "access": {"kind": "records", "portal": "data.example.org", "dataset_id": "demo-set"},
    "licence": {
        "name": "Licence Ouverte v2.0 (Etalab)",
        "url": "https://data.example.org/demo",
        "read_on": datetime.date(2026, 11, 26),
    },
    "last_update": {
        "date": datetime.date(2026, 10, 2),
        "url": "https://data.example.org/api/demo",
        "where": "Field modified of the dataset",
        "read_on": datetime.date(2026, 11, 26),
        "files": {"records": "ab" * 32},
    },
    "grain": "One row per programme",
    "years": {"first": 2019, "last": 2019},
    "format": "CSV",
    "encoding": "UTF-8",
    "generation": "G3",
    "traps": ["A trap"],
    "status": "verified",
    "verified_on": datetime.date(2026, 11, 26),
}

NO_LICENCE = {
    "name": "notspecified",
    "url": "https://www.data.gouv.fr/datasets/57559e6c88ee382aa2640390/",
    "read_on": datetime.date(2026, 11, 26),
}


def write(tmp_path: Path, **changes: object) -> Path:
    data = {**VALID, **changes}
    path = tmp_path / "demo.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


def test_valid_file_loads(tmp_path: Path) -> None:
    source = load_source(write(tmp_path))
    assert source.id == "demo"
    assert (source.first_year, source.last_year) == (2019, 2019)
    assert source.licence.read_on == datetime.date(2026, 11, 26)


def test_last_update_loads_and_may_be_empty(tmp_path: Path) -> None:
    last_update = load_source(write(tmp_path)).last_update
    assert last_update is not None
    assert last_update.date == datetime.date(2026, 10, 2)
    assert last_update.url == "https://data.example.org/api/demo"
    assert last_update.where == "Field modified of the dataset"
    assert last_update.read_on == datetime.date(2026, 11, 26)
    assert last_update.files == {"records": "ab" * 32}
    assert load_source(write(tmp_path, last_update=None)).last_update is None


ARCHIVE = {
    "kind": "archive",
    "download_url": "https://x/a.zip",
    "member": "A.TXT",
    "series": ["S1"],
}


def with_series(value: object, **access: object) -> dict[str, object]:
    return {
        "access": access or ARCHIVE,
        "last_update": {
            **VALID["last_update"],
            "files": {"A.TXT": "ab" * 32},
            "series_sha256": value,
        },  # type: ignore[dict-item]
    }


def test_last_update_series_sha256_loads_for_an_archive_source_and_is_optional(
    tmp_path: Path,
) -> None:
    source = load_source(write(tmp_path, **with_series({"A.TXT": "cd" * 32})))
    assert source.last_update is not None
    assert source.last_update.series_sha256 == {"A.TXT": "cd" * 32}
    assert load_source(write(tmp_path)).last_update.series_sha256 == {}  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        (
            with_series({"A.TXT": "cd" * 32}, kind="records", portal="p", dataset_id="d"),
            r"^demo\.yaml: last_update\.series_sha256: allowed only for a source of kind archive",
        ),
        (
            with_series({"B.TXT": "cd" * 32}),
            r"^demo\.yaml: last_update\.series_sha256\.B\.TXT: must be a key of last_update\.files",
        ),
        (
            with_series({"A.TXT": "CD" * 32}),
            r"^demo\.yaml: last_update\.series_sha256\.A\.TXT: must be a SHA-256 in lowercase",
        ),
        (with_series(["A.TXT"]), r"^demo\.yaml: last_update\.series_sha256: must be a mapping"),
    ],
    ids=["not an archive", "key not in files", "not lowercase hexadecimal", "not a mapping"],
)
def test_last_update_series_sha256_breaks_a_rule(
    tmp_path: Path, changes: dict[str, object], message: str
) -> None:
    with pytest.raises(ManifestError, match=message):
        load_source(write(tmp_path, **changes))


def test_last_update_is_a_required_key(tmp_path: Path) -> None:
    data = {key: value for key, value in VALID.items() if key != "last_update"}
    path = tmp_path / "demo.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ManifestError, match=r"^demo\.yaml: last_update: missing"):
        load_source(path)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"where": ""}, r"^demo\.yaml: last_update\.where"),
        ({"url": None}, r"^demo\.yaml: last_update\.url"),
        ({"date": "soon"}, r"^demo\.yaml: last_update\.date: must be a date"),
        ({"other": 1}, r"^demo\.yaml: last_update\.other: unknown field"),
        ({"files": {}}, r"^demo\.yaml: last_update\.files: must not be empty"),
        ({"files": {"records": "ABC"}}, r"^demo\.yaml: last_update\.files\.records: must be a SHA"),
        (
            {"date": datetime.date(2026, 11, 20), "read_on": datetime.date(2026, 11, 19)},
            r"^demo\.yaml: last_update\.date: must not be after its read_on date",
        ),
    ],
)
def test_invalid_last_update_names_the_field(
    tmp_path: Path, changes: dict[str, object], message: str
) -> None:
    last_update = {**VALID["last_update"], **changes}  # type: ignore[dict-item]
    with pytest.raises(ManifestError, match=message):
        load_source(write(tmp_path, last_update=last_update))


def test_last_update_missing_key_is_named(tmp_path: Path) -> None:
    last_update = {**VALID["last_update"]}  # type: ignore[dict-item]
    del last_update["read_on"]
    with pytest.raises(ManifestError, match=r"^demo\.yaml: last_update\.read_on: missing"):
        load_source(write(tmp_path, last_update=last_update))


def test_invalid_yaml_names_the_file(tmp_path: Path) -> None:
    path = tmp_path / "broken.yaml"
    path.write_text("id: [unclosed", encoding="utf-8")
    with pytest.raises(ManifestError, match=r"^broken\.yaml: not valid YAML"):
        load_source(path)


def test_missing_field_names_file_and_field(tmp_path: Path) -> None:
    path = write(tmp_path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    del data["producer"]
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ManifestError, match=r"^demo\.yaml: producer: missing"):
        load_source(path)


def test_unknown_field_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match=r"^demo\.yaml: licence_name: unknown field"):
        load_source(write(tmp_path, licence_name="x"))


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"id": "other"}, r"^demo\.yaml: id: 'other' must equal the file name"),
        ({"status": "done"}, r"^demo\.yaml: status: must be one of"),
        ({"years": {"first": 2020, "last": 2019}}, r"^demo\.yaml: years\.last"),
        ({"years": {"first": "2019", "last": 2019}}, r"^demo\.yaml: years\.first"),
        ({"verified_on": "yesterday"}, r"^demo\.yaml: verified_on: must be a date"),
        ({"traps": []}, r"^demo\.yaml: traps: must be a non-empty list"),
        ({"access": {"kind": "ftp"}}, r"^demo\.yaml: access\.kind"),
        (
            {"access": {"kind": "records", "portal": "p"}},
            r"^demo\.yaml: access\.dataset_id: missing",
        ),
        (
            {"licence": {**VALID["licence"], "url": ""}},  # type: ignore[dict-item]
            r"^demo\.yaml: licence\.url",
        ),
        (
            {"licence": {**VALID["licence"], "notice": "   "}},  # type: ignore[dict-item]
            r"^demo\.yaml: licence\.notice: must be a non-empty",
        ),
        (
            {"licence": {"name": "x", "url": "https://x"}},
            r"^demo\.yaml: licence\.read_on: missing",
        ),
    ],
)
def test_invalid_field_fails_with_file_and_field(
    tmp_path: Path, changes: dict[str, object], message: str
) -> None:
    with pytest.raises(ManifestError, match=message):
        load_source(write(tmp_path, **changes))


def test_no_declared_licence_needs_basis_and_decision(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match=r"^demo\.yaml: licence\.basis: missing"):
        load_source(write(tmp_path, licence=NO_LICENCE))
    with pytest.raises(ManifestError, match=r"^demo\.yaml: licence\.decision: missing"):
        load_source(write(tmp_path, licence={**NO_LICENCE, "basis": "Articles L321-1, L322-1"}))


def test_no_declared_licence_loads_with_basis_and_decision(tmp_path: Path) -> None:
    licence = {
        **NO_LICENCE,
        "basis": "Articles L321-1, L322-1",
        "decision": "Project owner, 26 November 2026",
    }
    source = load_source(write(tmp_path, licence=licence))
    assert source.licence.basis == "Articles L321-1, L322-1"
    assert source.licence.decision == "Project owner, 26 November 2026"


@pytest.mark.parametrize(
    "name", ["NotSpecified", "notspecified ", " NOTSPECIFIED", "NOTSPECIFIED\t"]
)
def test_no_declared_licence_name_is_normalised(tmp_path: Path, name: str) -> None:
    with pytest.raises(ManifestError, match=r"^demo\.yaml: licence\.basis: missing"):
        load_source(write(tmp_path, licence={**NO_LICENCE, "name": name}))


def test_duplicate_key_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "demo.yaml"
    path.write_text(yaml.safe_dump(VALID) + "title: Other\n", encoding="utf-8")
    with pytest.raises(ManifestError, match=r"^demo\.yaml: not valid YAML.*duplicate key 'title'"):
        load_source(path)


def test_duplicate_key_in_a_nested_mapping_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "demo.yaml"
    text = yaml.safe_dump(VALID).replace("  last: 2019\n", "  last: 2019\n  last: 2020\n")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ManifestError, match=r"duplicate key 'last'"):
        load_source(path)


def test_future_dates_are_refused(tmp_path: Path) -> None:
    future = datetime.date.today() + datetime.timedelta(days=1)
    with pytest.raises(ManifestError, match=r"^demo\.yaml: verified_on: must not be in the future"):
        load_source(write(tmp_path, verified_on=future))
    with pytest.raises(
        ManifestError, match=r"^demo\.yaml: licence\.read_on: must not be in the future"
    ):
        load_source(write(tmp_path, licence={**VALID["licence"], "read_on": future}))  # type: ignore[dict-item]


def test_today_is_accepted(tmp_path: Path) -> None:
    load_source(write(tmp_path, verified_on=datetime.date.today()))


def test_archive_access_needs_its_keys(tmp_path: Path) -> None:
    access = {"kind": "archive", "download_url": "https://x/a.zip", "member": "A.TXT"}
    with pytest.raises(ManifestError, match=r"^demo\.yaml: access\.series: missing"):
        load_source(write(tmp_path, access=access))
    source = load_source(write(tmp_path, access={**access, "series": ["S1"]}))
    assert source.access["series"] == ["S1"]


@pytest.mark.parametrize("source_id", ["ameco-net-lending", "ameco-gross-debt", "ameco-gdp"])
def test_shipped_ameco_is_read_from_the_commission_under_cc_by(source_id: str) -> None:
    source = load_manifest(MANIFEST_DIR)[source_id]
    assert source.access["kind"] == "archive"
    assert source.access["download_url"].startswith("https://ec.europa.eu/")
    assert "dbnomics" not in source.access["download_url"].lower()
    assert all(code.startswith("FRA.") for code in source.access["series"])
    assert "CC BY 4.0" in source.licence.name
    assert source.licence.url == "https://commission.europa.eu/legal-notice_en"
    assert source.licence.notice is not None
    assert source.last_update is not None
    assert set(source.last_update.series_sha256) == set(source.last_update.files)


@pytest.mark.parametrize(
    "source_id",
    [
        "stability-programme-france-2001-01",
        "stability-programme-france-2004-12",
        "stability-programme-france-2006-12",
        "stability-programme-france-2007-11",
        *(f"stability-programme-france-{year}" for year in range(2016, 2025)),
        "medium-term-plan-france-2024",
        "progress-report-france-2025",
        "progress-report-france-2026",
    ],
)
def test_shipped_typed_government_document_has_no_declared_licence(source_id: str) -> None:
    licence = load_manifest(MANIFEST_DIR)[source_id].licence
    assert licence.name == "notspecified"
    assert licence.basis is not None
    assert "L321-1" in licence.basis
    assert "L322-1" in licence.basis
    assert licence.decision is not None
    assert licence.decision.startswith("Project owner")


@pytest.mark.parametrize(
    ("source_id", "notice"),
    [
        ("programming-law-2009-2012", "https://www.senat.fr/mentions-legales.html"),
        ("programming-law-2011-2014", "https://www.senat.fr/mentions-legales.html"),
        ("programming-law-2012-2017", "https://www.assemblee-nationale.fr/dyn/info-site"),
        ("programming-law-2014-2019", "https://www.assemblee-nationale.fr/dyn/info-site"),
        ("programming-law-2018-2022", "https://www.assemblee-nationale.fr/dyn/info-site"),
        ("programming-law-2023-2027", "https://www.assemblee-nationale.fr/dyn/info-site"),
    ],
)
def test_shipped_programming_law_rests_on_the_notice_of_the_assembly_that_hosts_its_text(
    source_id: str, notice: str
) -> None:
    licence = load_manifest(MANIFEST_DIR)[source_id].licence
    assert licence.name == "notspecified"
    assert licence.url == notice
    assert licence.basis is not None
    assert "L.122-5 du code de la propriété intellectuelle" in licence.basis
    assert licence.decision is not None
    assert licence.decision.startswith("Project owner")


@pytest.mark.parametrize("year", [2012, 2014, 2018, 2025, 2026])
def test_shipped_finance_law_rests_on_the_notice_of_the_assembly_that_hosts_its_text(
    year: int,
) -> None:
    licence = load_manifest(MANIFEST_DIR)[f"finance-law-{year}"].licence
    assert licence.name == "notspecified"
    assert licence.url == (
        "https://www.senat.fr/mentions-legales.html"
        if year == 2025
        else "https://www.assemblee-nationale.fr/dyn/info-site"
    )
    assert licence.basis is not None
    assert "L.122-5 du code de la propriété intellectuelle" in licence.basis
    assert licence.decision is not None
    assert licence.decision.startswith("Project owner")


def test_shipped_2015_stability_programme_is_under_the_licence_of_budget_gouv() -> None:
    licence = load_manifest(MANIFEST_DIR)["stability-programme-france-2015"].licence
    assert licence.name == "Licence Ouverte v2.0 (Etalab)"
    assert licence.url == "https://www.budget.gouv.fr/mentions-legales"


def test_shipped_text_makes_no_absolute_gzip_claim() -> None:
    source = load_manifest(MANIFEST_DIR)["plrg-2024-execution"]
    assert "each served gzip" not in source.format
    assert "only when the client sends Accept-Encoding gzip" in source.format
    assert re.search(r"asks for gzip", " ".join(source.traps))


def test_load_manifest_names_the_failing_file(tmp_path: Path) -> None:
    write(tmp_path)
    (tmp_path / "bad.yaml").write_text("id: bad\n", encoding="utf-8")
    with pytest.raises(ManifestError, match=r"^bad\.yaml: "):
        load_manifest(tmp_path)


def test_shipped_manifest_has_the_six_kinds_of_access() -> None:
    sources = load_manifest(MANIFEST_DIR)
    kinds = {source.access["kind"] for source in sources.values()}
    assert kinds == {"records", "attachments", "data_gouv", "archive", "manual", "url_file"}
    for source in sources.values():
        assert source.licence.url.startswith("https://")
        assert source.licence.read_on >= datetime.date(2026, 11, 26)


def test_shipped_last_update_dates_are_the_producer_dates() -> None:
    sources = load_manifest(MANIFEST_DIR)
    expected = {
        "ameco-net-lending": (datetime.date(2026, 11, 30), "economy-finance.ec.europa.eu"),
        "lfi-2019-voted": (datetime.date(2019, 3, 21), "data.economie.gouv.fr/api/"),
        "plrg-2024-execution": (datetime.date(2025, 4, 29), "plrg-2024/attachments"),
        "plr-2015-execution": (datetime.date(2016, 6, 6), "www.data.gouv.fr/api/1/datasets/"),
        "stability-programme-france-2001-01": (datetime.date(2001, 1, 11), "recommendation_en"),
        "stability-programme-france-2004-12": (datetime.date(2004, 12, 7), "2004-05_en.htm"),
        "stability-programme-france-2006-12": (datetime.date(2006, 12, 6), "2006-07_en.htm"),
        "stability-programme-france-2007-11": (datetime.date(2007, 11, 30), "2007-08_en.htm"),
        "stability-programme-france-2015": (datetime.date(2015, 4, 15), "info.gouv.fr"),
        "stability-programme-france-2016": (datetime.date(2016, 4, 13), "commission.europa.eu"),
        "stability-programme-france-2017": (datetime.date(2017, 4, 12), "Articles/2017/04/12"),
        "stability-programme-france-2018": (datetime.date(2018, 4, 13), "Articles/2018/04/12"),
        "stability-programme-france-2019": (datetime.date(2019, 4, 10), "Articles/2019/04/10"),
        "stability-programme-france-2020": (datetime.date(2020, 4, 15), "web.archive.org"),
        "stability-programme-france-2021": (datetime.date(2021, 4, 14), "Articles/2021/04/14"),
        "stability-programme-france-2022": (datetime.date(2022, 7, 29), "Articles/2022/07/29"),
        "stability-programme-france-2023": (datetime.date(2023, 4, 26), "Articles/2023/04/26"),
        "stability-programme-france-2024": (datetime.date(2024, 4, 17), "Articles/2024/04/17"),
        "medium-term-plan-france-2024": (datetime.date(2024, 10, 23), "Articles/2024/10/23"),
        "progress-report-france-2025": (datetime.date(2025, 4, 16), "Articles/2025/04/16"),
        "progress-report-france-2026": (datetime.date(2026, 4, 22), "Articles/2026/04/22"),
        "programming-law-2009-2012": (datetime.date(2009, 2, 11), "pjl08-055"),
        "programming-law-2011-2014": (datetime.date(2010, 12, 29), "pjl10-066"),
        "programming-law-2012-2017": (datetime.date(2013, 1, 1), "pjl12-069"),
        "programming-law-2014-2019": (datetime.date(2014, 12, 30), "pjl14-045"),
        "programming-law-2018-2022": (datetime.date(2018, 1, 23), "pjl17-040"),
        "programming-law-2023-2027": (datetime.date(2023, 12, 19), "pjl22-071"),
        "resf-plf-2010": (datetime.date(2009, 9, 30), "dossier-legislatif/pjlf2010"),
        "resf-plf-2018": (datetime.date(2017, 10, 3), "Articles/2017/10/03"),
    }
    for source_id, (date, host) in expected.items():
        last_update = sources[source_id].last_update
        assert last_update is not None
        assert last_update.date == date
        assert host in last_update.url
        assert last_update.read_on >= datetime.date(2026, 11, 26)


def test_shipped_2015_execution_uses_the_legal_basis() -> None:
    licence = load_manifest(MANIFEST_DIR)["plr-2015-execution"].licence
    assert licence.name == "notspecified"
    assert licence.basis is not None
    assert "L321-1" in licence.basis
    assert "L322-1" in licence.basis
    assert licence.decision is not None
    assert licence.decision.startswith("Project owner")


@pytest.mark.parametrize(
    ("source_id", "year"),
    [(f"resf-plf-{year}", year) for year in [1999, *range(2001, 2026)]] + [("plf-2000-bill", 2000)],
)
def test_shipped_budget_bill_documents_are_one_year_each_under_the_legal_basis(
    source_id: str, year: int
) -> None:
    source = load_manifest(MANIFEST_DIR)[source_id]
    assert (source.first_year, source.last_year) == (year, year)
    assert source.licence.name == "notspecified"
    assert source.licence.basis is not None
    assert "L321-1" in source.licence.basis
    assert "L322-1" in source.licence.basis
    assert source.licence.decision is not None
    assert source.licence.decision.startswith("Project owner")


def test_shipped_bill_of_2000_is_the_bill_under_the_notice_of_the_assemblee_nationale() -> None:
    sources = load_manifest(MANIFEST_DIR)
    assert "resf-plf-2000" not in sources
    source = sources["plf-2000-bill"]
    assert (source.first_year, source.last_year) == (2000, 2000)
    assert "n° 1805" in source.title
    assert source.licence.url == "https://www.assemblee-nationale.fr/dyn/info-site"
    assert source.licence.basis is not None
    assert "à des fins commerciales ou publicitaires étant interdite" in source.licence.basis


def _producer_site_matches(producer: str, access: dict[str, object]) -> bool | None:
    """Tell whether the site that a producer names is the site of the access.

    Returns None when the producer names no site after "through" or "on ... only".
    """
    named = re.search(r"(?:through|on) (\S+?)(?: only)?$", producer)
    if named is None:
        return None
    site = named.group(1)
    hosts = {str(access["portal"])} if "portal" in access else set()
    if access["kind"] == "data_gouv":
        hosts.add("data.gouv.fr")
    for key in ("download_url", "page_url"):
        if key in access:
            hosts.add(urlparse(str(access[key])).hostname or "")
    return any(host == site or host.endswith("." + site) for host in hosts)


def test_shipped_producer_site_is_the_site_of_the_access() -> None:
    results = {
        source_id: _producer_site_matches(source.producer, source.access)
        for source_id, source in load_manifest(MANIFEST_DIR).items()
    }
    assert [i for i, ok in results.items() if ok is False] == []
    assert sum(ok is True for ok in results.values()) > 60


def test_producer_site_check_refuses_a_wrong_site() -> None:
    access = {"kind": "data_gouv", "dataset_id": "x"}
    assert _producer_site_matches("Budget, through data.economie.gouv.fr", access) is False
    assert _producer_site_matches("Budget, on data.gouv.fr only", access) is True


def test_licence_notice_loads_and_may_be_absent(tmp_path: Path) -> None:
    assert load_source(write(tmp_path)).licence.notice is None
    licence = {**VALID["licence"], "notice": "© Someone, 2026"}  # type: ignore[dict-item]
    assert load_source(write(tmp_path, licence=licence)).licence.notice == "© Someone, 2026"


URL_FILE = {
    "kind": "url_file",
    "download_url": "https://bdm.insee.fr/series/sdmx/data/DEMO?lastNObservations=1",
    "file_name": "demo.xml",
    "page_url": "https://www.insee.fr/fr/statistiques/serie/001",
}


def test_url_file_access_loads_with_and_without_a_canonical_form(tmp_path: Path) -> None:
    assert load_source(write(tmp_path, access=URL_FILE)).access == URL_FILE
    with_form = {**URL_FILE, "canonical": "insee_sdmx"}
    assert load_source(write(tmp_path, access=with_form)).access["canonical"] == "insee_sdmx"


@pytest.mark.parametrize(
    ("access", "error"),
    [
        (
            {k: v for k, v in URL_FILE.items() if k != "file_name"},
            r"^demo\.yaml: access\.file_name: missing",
        ),
        ({**URL_FILE, "sha256": "ab" * 32}, r"^demo\.yaml: access\.sha256: unknown field"),
        ({**URL_FILE, "file_name": "a/b.xml"}, r"^demo\.yaml: access\.file_name: must be a file"),
        (
            {**URL_FILE, "canonical": "insee"},
            r"^demo\.yaml: access\.canonical: must be one of .*got 'insee'",
        ),
        ({**URL_FILE, "canonical": ""}, r"^demo\.yaml: access\.canonical"),
    ],
    ids=["no file name", "unknown key", "path as name", "unknown form", "empty form"],
)
def test_url_file_access_with_a_bad_key_stops_the_load(
    tmp_path: Path, access: dict[str, object], error: str
) -> None:
    with pytest.raises(ManifestError, match=error):
        load_source(write(tmp_path, access=access))


def test_canonical_key_is_unknown_for_another_kind(tmp_path: Path) -> None:
    access = {**VALID["access"], "canonical": "insee_sdmx"}  # type: ignore[dict-item]
    with pytest.raises(ManifestError, match=r"^demo\.yaml: access\.canonical: unknown field"):
        load_source(write(tmp_path, access=access))


MANUAL = {
    "kind": "manual",
    "page_url": "https://example.org/page",
    "download_url": "https://example.org/files/16267",
    "sha256": "ab" * 32,
}


@pytest.mark.parametrize(
    ("download_url", "name"),
    [
        ("https://example.org/doc.pdf?filename=doc_fr.pdf", "doc_fr.pdf"),
        ("https://example.org/files/16267", "16267"),
    ],
    ids=["filename form", "path form"],
)
def test_manual_access_with_a_plain_name_loads(
    tmp_path: Path, download_url: str, name: str
) -> None:
    access = {**MANUAL, "download_url": download_url}
    assert load_source(write(tmp_path, access=access)).access["download_url"] == download_url
    assert manual_file_name(download_url, "demo.yaml") == name


@pytest.mark.parametrize(
    "download_url",
    [
        "https://example.org/doc.pdf?filename=../x",
        "https://example.org/doc.pdf?filename=/x",
        "https://example.org/files/..%2Fx",
    ],
    ids=["folder part", "absolute", "decoded path form"],
)
def test_manual_access_with_a_name_that_is_a_path_stops_the_load(
    tmp_path: Path, download_url: str
) -> None:
    access = {**MANUAL, "download_url": download_url}
    with pytest.raises(ManifestError, match=r"^demo\.yaml: access\.download_url: the name of"):
        load_source(write(tmp_path, access=access))


def plain_scalars(node: yaml.Node) -> list[yaml.ScalarNode]:
    if isinstance(node, yaml.ScalarNode):
        return [node] if node.style is None else []
    if isinstance(node, yaml.SequenceNode):
        children = node.value
    else:
        children = [child for pair in node.value for child in pair]
    return [leaf for child in children for leaf in plain_scalars(child)]


def comment_cuts(text: str) -> list[int]:
    """Give the lines where a value without quotes is followed by ` #`, a YAML comment."""
    lines = text.splitlines()
    return [
        node.end_mark.line + 1
        for node in plain_scalars(yaml.compose(text))
        if re.match(r"\s+#", lines[node.end_mark.line][node.end_mark.column :])
    ]


def test_comment_cuts_finds_a_value_that_a_hash_ends_and_spares_a_quoted_one() -> None:
    cut = "key: Project owner, 21 December (issue #310)\nother: ok\n"
    quoted = 'key: "Project owner, 21 December (issue #310)"\n'

    assert comment_cuts(cut) == [1]
    assert comment_cuts(quoted) == []


def test_no_value_of_a_manifest_file_is_cut_by_a_comment() -> None:
    cut = {
        path.name: lines
        for path in sorted(MANIFEST_DIR.glob("*.yaml"))
        if (lines := comment_cuts(path.read_text(encoding="utf-8")))
    }

    assert cut == {}, "a value is cut by ` #`; put it in quotes (file: lines)"
