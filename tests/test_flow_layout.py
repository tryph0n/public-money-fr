"""Tests of the places of the bands of a flow chart (`web.flow_layout`)."""

import pytest

from web.flow_layout import (
    BETWEEN,
    LINE_HEIGHT,
    SPLIT,
    Band,
    Flow,
    Form,
    Layout,
    drawn_true_from,
    layout,
)

OVER = Form("over", left=0, trunk=100, inflow_letters=12, outflow_letters=12)
FROM_LEFT = Form("from left", left=80, trunk=200, inflow_letters=12, outflow_letters=30)
FORMS = pytest.mark.parametrize("form", [OVER, FROM_LEFT], ids=lambda form: form.name)
SMALL, LARGE = 2024, 2025


def flow(label: str, amount: float, inflow: bool) -> Flow:
    return Flow(label, amount, inflow, "revenue" if inflow else "spending")


#: The total of 2024 is 50 and the one of 2025 is 80. The name of « a » is longer than a line, so
#: its text is higher than its thin branch.
YEARS = {
    SMALL: [
        flow("a name that is long : 5", 5, True),
        flow("b : 45", 45, True),
        flow("c : 30", 30, False),
        flow("d : 20", 20, False),
    ],
    LARGE: [
        flow("a name that is long : 8", 8, True),
        flow("e : 12", 12, True),
        flow("b : 60", 60, True),
        flow("c : 10", 10, False),
        flow("d : 70", 70, False),
    ],
}


def side(drawn: Layout, year: int, *, inflow: bool) -> list[Band]:
    """Return the bands of one side of a year, from the left of the trunk to its right."""
    return sorted((b for b in drawn.bands[year] if b.flow.inflow == inflow), key=lambda b: b.x)


@FORMS
@pytest.mark.parametrize("inflow", [True, False], ids=["inflows", "outflows"])
def test_each_side_of_a_year_fills_the_trunk_at_the_scale_of_the_largest_year(
    form: Form, inflow: bool
) -> None:
    drawn = layout(YEARS, form)

    for year, share in ((SMALL, 50 / 80), (LARGE, 1)):
        bands = side(drawn, year, inflow=inflow)
        assert bands[0].x == pytest.approx(form.left)
        for band, following in zip(bands, bands[1:], strict=False):
            assert following.x == pytest.approx(band.x2 + SPLIT)
        assert bands[-1].x2 + SPLIT == pytest.approx(form.left + form.trunk * share)
        for band in bands:
            thickness = band.flow.amount * form.trunk / 80
            assert band.x2 - band.x == pytest.approx(thickness - SPLIT)
            assert band.y2 - band.y == pytest.approx(thickness)


@FORMS
def test_the_branches_and_the_names_of_a_year_are_one_under_the_other_on_each_side_of_the_node(
    form: Form,
) -> None:
    drawn = layout(YEARS, form)

    for bands in drawn.bands.values():
        above = [b for b in bands if b.flow.inflow]
        below = [b for b in bands if not b.flow.inflow]
        for one_side in (above, below):
            edges = [
                (
                    min(b.y, b.first_line - LINE_HEIGHT / 2),
                    max(b.y2, b.first_line + LINE_HEIGHT * (len(b.lines) - 0.5)),
                )
                for b in one_side
            ]
            for (_, bottom), (top, _) in zip(edges, edges[1:], strict=False):
                assert top >= bottom + BETWEEN - 0.001
            assert edges[0][0] >= 0 and edges[-1][1] <= drawn.height
        assert max(b.y2 for b in above) < drawn.node < min(b.y for b in below)


@FORMS
def test_no_branch_crosses_the_band_of_another_flow(form: Form) -> None:
    drawn = layout(YEARS, form)

    for year in YEARS:
        # A branch that goes to the right passes over each band on its right: that band must have
        # left the trunk above it (an outflow) or join the trunk below it (an inflow).
        outflows = side(drawn, year, inflow=False)
        for left, right in zip(outflows, outflows[1:], strict=False):
            assert right.y2 <= left.y
        inflows = side(drawn, year, inflow=True)
        for left, right in zip(inflows, inflows[1:], strict=False):
            if form.inflows_from_left:
                assert right.y2 <= left.y
            else:
                assert left.y2 <= right.y


def test_an_amount_too_small_for_the_scale_is_a_line_and_a_name_is_cut_at_ordinary_spaces() -> None:
    label = "un nom long :\u00a00,01\u00a0Md€"
    years = {2025: [flow(label, 0.01, True), flow("b", 99.99, True), flow("c", 100, False)]}

    thin = layout(years, OVER).bands[2025][0]

    assert (thin.x2 - thin.x, thin.y2 - thin.y) == (1, pytest.approx(2))
    assert drawn_true_from(OVER, 100) == pytest.approx(2)
    assert thin.lines == ("un nom long", ":\u00a00,01\u00a0Md€")
