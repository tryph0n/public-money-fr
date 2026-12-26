"""The blocks of a part of a page that reads marts, or a message while one is not published yet."""

from collections.abc import Callable

from web.model import Block, MartRef, Marts, Paragraph

NOT_PUBLISHED = Paragraph("Les données de cette partie ne sont pas encore publiées.")


def mart_blocks(
    marts: Marts, make: Callable[..., tuple[Block, ...]], *refs: MartRef
) -> tuple[Block, ...]:
    """Return the blocks that `make` gives for the marts, or the message that they are not there.

    Args:
        marts: The marts that the build gave to the page.
        make: Called with the `Mart` of each reference, in the order of `refs`.
        refs: The marts that this part of the page reads, each one named in `Page.marts`.
    """
    published = [mart for ref in refs if (mart := marts[ref]) is not None]
    return make(*published) if len(published) == len(refs) else (NOT_PUBLISHED,)
