"""Errors raised by the parser."""

from __future__ import annotations

__all__ = ["QuerySyntaxError"]


class QuerySyntaxError(ValueError):
    """Raised when a string is not valid in the query language.

    The message ends with the offending text and a caret under the error position.

    Attributes:
        text: The string being parsed.
        position: Character offset of the error in `text`.
    """

    def __init__(self, message: str, text: str, position: int):
        self.text = text
        self.position = position
        pointer = " " * position + "^"
        super().__init__(f"{message} (at position {position})\n  {text}\n  {pointer}")
