"""Read a `Part` of a rule as one list of blocks, whatever its place on the page."""

from web.model import Block, ChartRow
from web.pages.rules import Part


def flat(part: Part) -> tuple[Block, ...]:
    """Return the blocks of the section, of its folds, then the answers of its caveats.

    Charts side by side come one after the other.
    """
    return (
        *(
            each
            for block in part.blocks
            for each in (block.charts if isinstance(block, ChartRow) else (block,))
        ),
        *(block for fold in part.folds for block in fold.blocks),
        *(block for caveat in part.caveats for block in caveat.answer),
    )
