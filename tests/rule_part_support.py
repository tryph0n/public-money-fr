"""Read a `Part` of a rule as one list of blocks, whatever its place on the page."""

from web.model import Block
from web.pages.rules import Part


def flat(part: Part) -> tuple[Block, ...]:
    """Return the blocks of the section, of its folds, then the answers of its caveats."""
    return (
        *part.blocks,
        *(block for fold in part.folds for block in fold.blocks),
        *(block for caveat in part.caveats for block in caveat.answer),
    )
