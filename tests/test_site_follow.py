"""A control that follows another: the checks of the model and of the build, and the settings."""

from pathlib import Path

import pytest

from core.publish.reader import MARTS_DIR_ENV
from tests.download_support import FAMILY, build, settings_of
from tests.follow_support import PROGRAMME, follow_page
from tests.sources_support import AMECO, MART, OPEN, write_mart
from web.download import DownloadError
from web.model import Option, Reading, Select


@pytest.mark.parametrize(
    ("leader", "options", "message"),
    [
        (None, (Option("a", "A", of=("x",)),), "has `of` and the control follows none"),
        (FAMILY, (Option("a", "A", of=("Marine",)),), "'Marine', which is not one of the options"),
    ],
    ids=["no leader", "a value that the leader lacks"],
)
def test_an_option_that_goes_with_no_value_of_a_leader_is_refused(
    leader: Select | None, options: tuple[Option, ...], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        Select("programme", "Programme", options, "a", follows=leader)


@pytest.fixture
def marts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(MARTS_DIR_ENV, str(tmp_path / "marts"))
    write_mart(tmp_path / "marts", MART, [AMECO, OPEN])
    return tmp_path


def test_the_page_gives_the_script_the_leader_of_a_control_and_the_values_of_each_option(
    marts: Path,
) -> None:
    site = build(marts / "site", follow_page())
    html = (site / "depenses.html").read_text(encoding="utf-8")

    controls = {c["name"]: c for c in settings_of(html)["controls"]}  # type: ignore[attr-defined]
    assert controls["programme"]["follows"] == "famille"
    assert controls["famille"]["follows"] is None
    assert """<option value="École" data-of='["Éducation, culture"]'>""" in html


def test_a_reading_is_asked_only_for_the_choices_that_the_two_lists_can_give(marts: Path) -> None:
    pairs = [
        ("tous", "tous"),
        ("tous", "Soutien"),
        ("tous", "École"),
        ("tous", "Équipement"),
        ("Défense", "tous"),
        ("Défense", "Soutien"),
        ("Défense", "Équipement"),
        ("Éducation, culture", "tous"),
        ("Éducation, culture", "École"),
    ]
    readings = tuple(Reading("De 1 à 2.", keys={"famille": f, "programme": p}) for f, p in pairs)

    build(marts / "site", follow_page(readings=readings))

    with pytest.raises(DownloadError, match="0 readings for the choice"):
        build(marts / "other", follow_page(readings=readings[:-1]))


def test_a_control_listed_before_its_leader_stops_the_build(marts: Path) -> None:
    with pytest.raises(DownloadError, match=r"\('famille'\) must come before it"):
        build(marts / "site", follow_page(leader_first=False))


def test_an_option_chosen_at_opening_that_the_leader_does_not_show_stops_the_build(
    marts: Path,
) -> None:
    leader = Select("famille", "Famille", FAMILY.options, "Défense")
    follower = Select("programme", "Programme", PROGRAMME.options, "École", follows=leader)

    with pytest.raises(DownloadError, match="chosen at opening does not show"):
        build(marts / "site", follow_page(follower, leader))
