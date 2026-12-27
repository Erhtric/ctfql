"""Errors raised by the parser."""

from __future__ import annotations

__all__ = ["QuerySyntaxError", "UnknownVariableError", "UnsupportedError"]


class QuerySyntaxError(ValueError):
    """Raised when a string is not valid in the query language.

    The message ends with the offending line of the text and a caret under the error position.

    Attributes:
        message: The description of the error, without the position and the pointer.
        text: The string being parsed.
        position: Character offset of the error in `text`.
    """

    def __init__(self, message: str, text: str, position: int):
        self.message = message
        self.text = text
        self.position = position
        start = text.rfind("\n", 0, position) + 1
        end = text.find("\n", position)
        line = text[start : len(text) if end < 0 else end]
        pointer = " " * (position - start) + "^"
        super().__init__(f"{message} (at position {position})\n  {line}\n  {pointer}")

    def __reduce__(self):
        return (type(self), (self.message, self.text, self.position))


class UnsupportedError(ValueError):
    """Raised by an `Adapter` for a query that uses a feature the adapter does not support."""


class UnknownVariableError(ValueError):
    """Raised by an `Adapter` for a query that names a variable its model does not have."""
