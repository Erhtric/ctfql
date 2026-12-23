"""Write syntax-tree nodes back as text. `parse(format(node)) == node` for every node."""

from __future__ import annotations

import re

from .ast import Assignment, Atom, Expression, Monotonicity, Node, Potential, Query

__all__ = ["format"]

_BARE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9]*")


def format(node: Node) -> str:
    """Write a `Query`, `Expression` or `Monotonicity` in the query language.

    Raises:
        ValueError: For an empty `Expression`, which has no textual form.
        TypeError: For any other object.
    """
    if isinstance(node, Query):
        return _query(node)
    if isinstance(node, Expression):
        return _expression(node)
    if isinstance(node, Monotonicity):
        upper = _target(node.variable, node.upper)
        lower = _target(node.variable, node.lower)
        return f"{upper} >= {lower}"
    raise TypeError(f"Cannot format object of type {type(node).__name__}")


def _expression(expression: Expression) -> str:
    if not expression.terms:
        raise ValueError("An empty Expression has no textual form")
    parts = []
    for i, (weight, query) in enumerate(expression.terms):
        body = _query(query)
        if abs(weight) != 1.0:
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
    return f"{_target(atom.variable, atom.subscript)}={atom.value}"


def _target(variable: str, subscript: tuple[Assignment, ...]) -> str:
    if not subscript:
        return _name(variable)
    return f"{_name(variable)}_{{{', '.join(_assignment(a) for a in subscript)}}}"


def _assignment(assignment: Assignment) -> str:
    if isinstance(assignment.value, Potential):
        return _target(assignment.value.variable, assignment.value.subscript)
    return f"{_name(assignment.variable)}={assignment.value}"


def _name(name: str) -> str:
    return name if _BARE_NAME.fullmatch(name) else f"`{name}`"


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else repr(float(value))
