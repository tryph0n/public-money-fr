"""Tests of the places of the bands of a flow chart (`web.flow_layout`)."""

import pytest

from web.flow_layout import (
    BETWEEN,
    BETWEEN_ITEMS,
    LINE_HEIGHT,
    LIST_BAR,
    TRUNK_HEIGHT,
    Flow,
    lists,
    sides,
)

SMALL, LARGE = 2024, 2025


def flow(name: str, amount: float, inflow: bool) -> Flow:
    return Flow(name, f"{amount} Md€", amount, inflow, "revenue" if inflow else "spending")


#: The total of 2024 is 50 and the one of 2025 is 80. The names of « a » and « d » are longer than a
#: line, so the text of « a » is higher than its thin band.
YEARS = {
    SMALL: [
        flow("a name that is long", 5, True),
        flow("b", 45, True),
        flow("c", 30, False),
        flow("d that is long too", 20, False),
    ],
    LARGE: [
        flow("a name that is long", 1, True),
        flow("e", 19, True),
        flow("b", 60, True),
        flow("c", 10, False),
        flow("d that is long too", 70, False),
    ],
}


@pytest.mark.parametrize("inflow", [True, False], ids=["inflows", "outflows"])
def test_the_bands_of_each_side_fill_the_trunk_of_the_year_at_one_scale_for_all_the_years(
    inflow: bool,
) -> None:
    drawn = sides(YEARS, 12, 12)

    for year, total in ((SMALL, 50), (LARGE, 80)):
        trunk = total * TRUNK_HEIGHT / 80
        assert drawn.trunks[year] == pytest.approx(trunk)
        edge = -trunk / 2
        for band in (b for b in drawn.bands[year] if b.flow.inflow == inflow):
            assert band.trunk == pytest.approx(edge)
            assert band.size == pytest.approx(band.flow.amount * TRUNK_HEIGHT / 80)
            edge += band.size
        assert edge == pytest.approx(trunk / 2)


@pytest.mark.parametrize("inflow", [True, False], ids=["inflows", "outflows"])
def test_the_ends_and_the_names_of_a_side_are_one_under_the_other_inside_the_drawing(
    inflow: bool,
) -> None:
    drawn = sides(YEARS, 12, 12)

    for bands in drawn.bands.values():
        # The amount of an inflow is a line more under its name.
        halves = [
            (b.end, max(b.size, LINE_HEIGHT * (len(b.lines) + inflow)) / 2)
            for b in bands
            if b.flow.inflow == inflow
        ]
        for (above, half), (under, following) in zip(halves, halves[1:], strict=False):
            assert under - following >= above + half + BETWEEN - 0.001
        assert halves[0][0] - halves[0][1] >= -drawn.height / 2 - 0.001
        assert halves[-1][0] + halves[-1][1] <= drawn.height / 2 + 0.001


def test_the_two_lists_have_their_title_their_names_and_their_bars_one_under_the_other() -> None:
    drawn = lists(YEARS, 12)

    for year, inflows in ((SMALL, 2), (LARGE, 3)):
        items = drawn.items[year]
        assert [item.share for item in items] == pytest.approx(
            [item.flow.amount / 70 for item in items]
        )
        bottom = 0.0
        for title, listed in zip(
            drawn.titles[year], (items[:inflows], items[inflows:]), strict=True
        ):
            assert title - LINE_HEIGHT / 2 >= bottom
            bottom = title + LINE_HEIGHT / 2
            for item in listed:
                top = item.bar - LIST_BAR / 2
                assert top - LINE_HEIGHT * len(item.lines) >= bottom + BETWEEN_ITEMS
                bottom = top + LIST_BAR
        assert bottom <= drawn.height


def test_a_name_is_cut_at_its_ordinary_spaces_only() -> None:
    years = {2025: [flow("un nom long\u00a0: 3\u202f%", 9, True), flow("c", 9, False)]}

    assert lists(years, 12).items[2025][0].lines == ("un nom", "long\u00a0: 3\u202f%")
