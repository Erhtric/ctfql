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
    Category,
    Comparison,
    Expression,
    Factor,
    Formula,
    Intervention,
    Nested,
    Node,
    Not,
    Or,
    PotentialOutcome,
    Product,
    Query,
    Ratio,
    Sum,
    Term,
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


def tree(node: Factor | Formula | PotentialOutcome | Intervention) -> str:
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
        for weight, term in node.terms:
            label, below = _describe(term)
            sign = "-" if weight < 0 else ""
            children.append((f"{sign}{_number(abs(weight))} * {label}", below))
        return ("Expression" if children else "Expression (empty)", children)
    if isinstance(node, Query):
        parts = [("atoms", node.atoms), ("evidence", node.evidence)]
        label = "Query" if node.source is None else f"Query from {_name(node.source)}"
        return (label, [(name, [_describe(f) for f in part]) for name, part in parts if part])
    if isinstance(node, Product):
        label = "Product" if node.factors else "Product (empty)"
        return (label, [_describe(f) for f in node.factors])
    if isinstance(node, Ratio):
        parts = [("numerator", node.numerator), ("denominator", node.denominator)]
        return ("Ratio", [(name, [_describe(part)]) for name, part in parts])
    if isinstance(node, Sum):
        bindings = [_describe(b) for b in node.bindings]
        return ("Sum", [("bindings", bindings), ("body", [_describe(node.body)])])
    if isinstance(node, (And, Or)):
        return (type(node).__name__, [_describe(f) for f in node.operands])
    if isinstance(node, Not):
        return ("Not", [_describe(node.operand)])
    if isinstance(node, Atom):
        label = f"Atom {_name(node.variable)}={_value(node.value)}"
        return (label, [_describe(i) for i in node.subscript])
    if isinstance(node, Comparison):
        if isinstance(node.right, PotentialOutcome):
            sides = [_describe(node.left), _describe(node.right)]
            return (f"Comparison {node.operator}", sides)
        label = f"Comparison {_name(node.left.variable)}{node.operator}{_value(node.right)}"
        return (label, [_describe(i) for i in node.left.interventions])
    if isinstance(node, PotentialOutcome):
        label = f"PotentialOutcome {_name(node.variable)}"
        return (label, [_describe(i) for i in node.interventions])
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
    for i, (weight, term) in enumerate(expression.terms):
        body = _weighted(abs(weight), term)
        if i == 0:
            parts.append(f"-{body}" if weight < 0 else body)
        else:
            parts.append(f" {'-' if weight < 0 else '+'} {body}")
    return "".join(parts)


def _weighted(weight: Fraction, term: Term) -> str:
    if term == Product(()):
        return _number(weight)
    if weight == 1:
        return _term(term)
    # Read from the left, "2 * (p + q) * r" doubles p and q: keep the weight outside.
    text = f"({_term(term)})" if _starts_with_expression(term) else _term(term)
    return f"{_number(weight)} * {text}"


def _starts_with_expression(term: Factor) -> bool:
    if isinstance(term, Product) and term.factors:
        return _starts_with_expression(term.factors[0])
    if isinstance(term, Ratio):
        return _starts_with_expression(term.numerator)
    return isinstance(term, Expression)


def _term(term: Factor) -> str:
    if isinstance(term, Query):
        return _query(term)
    if isinstance(term, Expression):
        return f"({_expression(term)})"
    if isinstance(term, Sum):
        bindings = ", ".join(_assignment(b) for b in term.bindings)
        return f"sum_{{{bindings}}} {_term(term.body)}"
    if isinstance(term, Ratio):
        numerator, denominator = _term(term.numerator), _term(term.denominator)
        if _ends_with_sum(term.numerator):
            numerator = f"({numerator})"
        if isinstance(term.denominator, (Product, Ratio, Sum)):
            denominator = f"({denominator})"
        return f"{numerator} / {denominator}"
    # A sum runs to the end of its term, so only the last factor can be one without parentheses.
    last = len(term.factors) - 1
    factors = [
        f"({_term(f)})" if isinstance(f, Ratio) or (isinstance(f, Sum) and i < last) else _term(f)
        for i, f in enumerate(term.factors)
    ]
    return " * ".join(factors) or "1"


def _ends_with_sum(term: Factor) -> bool:
    if isinstance(term, Product) and term.factors:
        return isinstance(term.factors[-1], Sum)
    return isinstance(term, Sum)


def _query(query: Query) -> str:
    symbol = "P" if query.source is None else f"P_{{{_name(query.source)}}}"
    gamma = ", ".join(_entry(f) for f in query.atoms)
    if not query.evidence:
        return f"{symbol}({gamma})"
    delta = ", ".join(_entry(f) for f in query.evidence)
    return f"{symbol}({gamma} | {delta})"


def _entry(entry: Formula | PotentialOutcome) -> str:
    if not isinstance(entry, PotentialOutcome):
        return _formula(entry)
    if entry.variable == "not" and not entry.interventions:
        return "`not`"  # without "=" or a subscript after it, the bare word is the operator
    return _target(entry.variable, entry.interventions)


# How tightly each operator binds; a formula needs parentheses inside a tighter one.
_OR, _AND, _NOT = 1, 2, 3


def _formula(formula: Formula, outer: int = 0) -> str:
    if isinstance(formula, Atom):
        return _atom(formula)
    if isinstance(formula, Comparison):
        return _comparison(formula)
    if isinstance(formula, Not):
        return f"not {_formula(formula.operand, _NOT)}"
    level, word = (_AND, " and ") if isinstance(formula, And) else (_OR, " or ")
    text = word.join(_formula(f, level) for f in formula.operands)
    return f"({text})" if level < outer else text


def _atom(atom: Atom) -> str:
    return f"{_target(atom.variable, atom.subscript)}={_value(atom.value)}"


def _comparison(comparison: Comparison) -> str:
    left, operator, right = comparison.left, comparison.operator, comparison.right
    if isinstance(right, PotentialOutcome):
        return f"{_outcome(left)}{operator}{_outcome(right)}"
    return f"{_target(left.variable, left.interventions)}{operator}{_value(right)}"


def _outcome(outcome: PotentialOutcome) -> str:
    # The empty subscript tells the variable Y_{} from the symbol Y.
    return _target(outcome.variable, outcome.interventions) + (
        "" if outcome.interventions else "_{}"
    )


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
    if isinstance(value, Category):
        return f'"{value.name}"'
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
