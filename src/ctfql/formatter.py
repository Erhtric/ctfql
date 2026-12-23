"""Write syntax-tree nodes back as text. `parse(format(node)) == node` for every node."""

from __future__ import annotations

import re
from fractions import Fraction

from .ast import Assignment, Atom, Expression, Node, Potential, Query, Value

__all__ = ["format"]

_BARE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9]*")
_BARE_SYMBOL = re.compile(r"[A-Za-z][A-Za-z0-9]*'*")


def format(node: Node) -> str:
    """Write a `Query` or `Expression` in the query language.

    The empty `Expression` is written as "0".

    Raises:
        TypeError: For any object that is not a `Query` or an `Expression`.
    """
    if isinstance(node, Query):
        return _query(node)
    if isinstance(node, Expression):
        return _expression(node)
    raise TypeError(f"Cannot format object of type {type(node).__name__}")


def _expression(expression: Expression) -> str:
    if not expression.terms:
        return "0"
    parts = []
    for i, (weight, query) in enumerate(expression.terms):
        body = _query(query)
        if abs(weight) != 1:
            body = f"{_number(abs(weight))} * {body}"
        if i == 0:
            parts.append(f"-{body}" if weight < 0 else body)
        else:
            parts.append(f" {'-' if weight < 0 else '+'} {body}")
    return "".join(parts)


def _query(query: Query) -> str:
    gamma = ", ".join(_atom(a) for a in query.atoms)
    if not query.evidence:
        return f"P({gamma})"
    delta = ", ".join(_atom(e) for e in query.evidence)
    return f"P({gamma} | {delta})"


def _atom(atom: Atom) -> str:
    return f"{_target(atom.variable, atom.subscript)}={_value(atom.value)}"


def _target(variable: str, subscript: tuple[Assignment, ...]) -> str:
    if not subscript:
        return _name(variable)
    return f"{_name(variable)}_{{{', '.join(_assignment(a) for a in subscript)}}}"


def _assignment(assignment: Assignment) -> str:
    if isinstance(assignment.value, Potential):
        return _target(assignment.value.variable, assignment.value.subscript)
    return f"{_name(assignment.variable)}={_value(assignment.value)}"


def _name(name: str) -> str:
    return name if _BARE_NAME.fullmatch(name) else f"`{name}`"


def _value(value: Value) -> str:
    if isinstance(value, int):
        return str(value)
    return value if _BARE_SYMBOL.fullmatch(value) else f"`{value}`"


def _number(value: Fraction) -> str:
    """An exact decimal when there is one (1/4 -> 0.25), else a fraction (1/3 -> 1/3)."""
    numerator, denominator = value.numerator, value.denominator
    if denominator == 1:
        return str(numerator)
    digits = 0
    while 10**digits % denominator and digits <= denominator.bit_length():
        digits += 1
    if 10**digits % denominator:
        return f"{numerator}/{denominator}"
    scaled = str(numerator * 10**digits // denominator).rjust(digits + 1, "0")
    return f"{scaled[:-digits]}.{scaled[-digits:]}"
