"""Base class of the errors that a parser of a manual file raises for a wrong layout."""


class ParserLayoutError(ValueError):
    """A manual file has another layout than its parser reads.

    The message names the file, the sheet or the column, and the cell or the row. `core extract`
    logs it as one error line; any other `ValueError` is a bug and keeps its traceback.
    """
