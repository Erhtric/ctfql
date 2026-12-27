"""Write syntax-tree nodes as text.

`format` writes the query language, with `parse(format(node)) == node` for every query and
expression, except that an `Expression` with a single term of weight 1 is written like its `Query`
and so is read back as a `Query`. `tree` draws the structure of a node, for people to read.
"""

from __future__ import annotations

import re
from fractions import Fraction

from .ast import (
    And,
    Assignment,
    Atom,
    Expression,
    Formula,
    Intervention,
    Nested,
    Node,
    Not,
    Or,
    Query,
    Value,
)

__all__ = ["format", "tree"]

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


def tree(node: Node | Formula | Intervention) -> str:
    """Draw the syntax tree of any node, one node per line.

        >>> from ctfql import parse, tree
        >>> print(tree(parse("P(Y_{X=1}=1 or not Z=0 | X=0)")))
        Query
        ├── atoms
        │   └── Or
        │       ├── Atom Y=1
        │       │   └── Assignment X=1
        │       └── Not
        │           └── Atom Z=0
        └── evidence
            └── Atom X=0

    Raises:
        TypeError: For any object that is not a syntax-tree node.
    """
    return "\n".join(_draw(*_describe(node)))


# A line of the drawing with the lines below it: a label and its children.
_Branch = tuple[str, list]


def _describe(node: object) -> _Branch:
    if isinstance(node, Expression):
        children = []
        for weight, query in node.terms:
            label, below = _describe(query)
            sign = "-" if weight < 0 else ""
            children.append((f"{sign}{_number(abs(weight))} * {label}", below))
        return ("Expression" if children else "Expression (empty)", children)
    if isinstance(node, Query):
        parts = [("atoms", node.atoms), ("evidence", node.evidence)]
        return ("Query", [(name, [_describe(f) for f in part]) for name, part in parts if part])
    if isinstance(node, (And, Or)):
        return (type(node).__name__, [_describe(f) for f in node.operands])
    if isinstance(node, Not):
        return ("Not", [_describe(node.operand)])
    if isinstance(node, Atom):
        label = f"Atom {_name(node.variable)}={_value(node.value)}"
        return (label, [_describe(i) for i in node.subscript])
    if isinstance(node, Nested):
        return (f"Nested {_name(node.variable)}", [_describe(i) for i in node.subscript])
    if isinstance(node, Assignment):
        return (f"Assignment {_assignment(node)}", [])
    raise TypeError(f"Cannot draw object of type {type(node).__name__}")


def _draw(label: str, children: list[_Branch]) -> list[str]:
    lines = [label.replace("\r", "\\r").replace("\n", "\\n")]  # one line per node
    for i, child in enumerate(children):
        last = i == len(children) - 1
        first_line, *rest = _draw(*child)
        lines.append(("└── " if last else "├── ") + first_line)
        lines += [("    " if last else "│   ") + line for line in rest]
    return lines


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
    gamma = ", ".join(_formula(f) for f in query.atoms)
    if not query.evidence:
        return f"P({gamma})"
    delta = ", ".join(_formula(f) for f in query.evidence)
    return f"P({gamma} | {delta})"


# How tightly each operator binds; a formula needs parentheses inside a tighter one.
_OR, _AND, _NOT = 1, 2, 3


def _formula(formula: Formula, outer: int = 0) -> str:
    if isinstance(formula, Atom):
        return _atom(formula)
    if isinstance(formula, Not):
        return f"not {_formula(formula.operand, _NOT)}"
    level, word = (_AND, " and ") if isinstance(formula, And) else (_OR, " or ")
    text = word.join(_formula(f, level) for f in formula.operands)
    return f"({text})" if level < outer else text


def _atom(atom: Atom) -> str:
    return f"{_target(atom.variable, atom.subscript)}={_value(atom.value)}"


def _target(variable: str, subscript: tuple[Intervention, ...]) -> str:
    if not subscript:
        return _name(variable)
    return f"{_name(variable)}_{{{', '.join(_assignment(a) for a in subscript)}}}"


def _assignment(assignment: Intervention) -> str:
    if isinstance(assignment, Nested):
        return _target(assignment.variable, assignment.subscript)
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
    # Only denominators 2**a * 5**b have a finite decimal expansion, with max(a, b) digits.
    twos = (denominator & -denominator).bit_length() - 1
    rest, fives = denominator >> twos, 0
    while rest % 5 == 0:
        rest, fives = rest // 5, fives + 1
    if rest != 1:
        return f"{numerator}/{denominator}"
    digits = max(twos, fives)
    scaled = str(numerator * 10**digits // denominator).rjust(digits + 1, "0")
    return f"{scaled[:-digits]}.{scaled[-digits:]}"
