r"""Write syntax-tree nodes in LaTeX.

    >>> from ctfql import parse, to_latex
    >>> print(to_latex(parse("P(Y_{X=1}=1 | X=0) - 1/2 * P(Y=1)")))
    P(Y_{X=1}=1 \mid X=0) - \frac{1}{2} \, P(Y=1)
    >>> print(to_latex(parse("sum_{Z=z} P(Y=y | X=x, Z=z) * P(Z=z)")))
    \sum_{z} P(Y=y \mid X=x, Z=z) \, P(Z=z)

The result is for people to read, and cannot be parsed back. It goes in math mode, and needs only
the package amsmath.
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
    Not,
    PotentialOutcome,
    Product,
    Query,
    Ratio,
    Sum,
    Term,
    Value,
)

__all__ = ["to_latex"]

_SPECIAL = {
    "\\": r"\textbackslash{}",
    "^": r"\textasciicircum{}",
    "~": r"\textasciitilde{}",
    **{c: "\\" + c for c in "_{}$%&#"},
}
_OPERATORS = {"=": "=", "<": " < ", "<=": r" \leq ", ">": " > ", ">=": r" \geq "}


def to_latex(node: Factor) -> str:
    """Write a query, an expression or a part of one in LaTeX, without the surrounding `$`.

    "Y!=0" is written with a crossed equals sign. In a sum, `M=m` is shortened to `m`.

    Raises:
        TypeError: For any other object.
    """
    if isinstance(node, Expression):
        return _expression(node)
    if isinstance(node, Factor):
        return _term(node)
    raise TypeError(f"Cannot write object of type {type(node).__name__} in LaTeX")


def _expression(expression: Expression) -> str:
    text = ""
    for weight, term in expression.terms:
        if text:
            text += " - " if weight < 0 else " + "
        elif weight < 0:
            text = "-"
        text += _weighted(abs(weight), term)
    return text or "0"


def _weighted(weight: Fraction, term: Term) -> str:
    if weight == 1:
        return _term(term)
    if weight.denominator == 1:
        number = str(weight.numerator)
    else:
        number = rf"\frac{{{weight.numerator}}}{{{weight.denominator}}}"
    return number if term == Product(()) else rf"{number} \, {_term(term)}"


def _term(term: Factor) -> str:
    if isinstance(term, Query):
        return _query(term)
    if isinstance(term, Expression):
        return _parentheses(_expression(term))
    if isinstance(term, Ratio):
        # Inside a fraction there is nothing to tell apart, so a sum of terms needs no parentheses.
        return rf"\frac{{{to_latex(term.numerator)}}}{{{to_latex(term.denominator)}}}"
    if isinstance(term, Sum):
        return rf"\sum_{{{', '.join(map(_binding, term.bindings))}}} {_term(term.body)}"
    last = len(term.factors) - 1  # a sum runs to the end of its term
    factors = [
        _parentheses(_term(f)) if isinstance(f, Sum) and i < last else _term(f)
        for i, f in enumerate(term.factors)
    ]
    return r" \, ".join(factors) or "1"


def _parentheses(text: str) -> str:
    return rf"\left( {text} \right)"


def _binding(binding: Assignment) -> str:
    symbol = _value(binding.value)
    if binding.value.rstrip("'").lower() == binding.variable.lower():
        return symbol
    return f"{_name(binding.variable)}={symbol}"


def _query(query: Query) -> str:
    symbol = "P" if query.source is None else f"P_{{{_text(query.source)}}}"
    text = ", ".join(map(_formula, query.atoms))
    if query.evidence:
        text += r" \mid " + ", ".join(map(_formula, query.evidence))
    return f"{symbol}({text})"


# How tightly each operator binds; a formula needs parentheses inside a tighter one.
_OR, _AND, _NOT = 1, 2, 3


def _formula(formula: Formula | PotentialOutcome, outer: int = 0) -> str:
    if isinstance(formula, PotentialOutcome):
        return _outcome(formula.variable, formula.interventions)
    if isinstance(formula, Atom):
        return f"{_outcome(formula.variable, formula.subscript)}={_value(formula.value)}"
    if isinstance(formula, Comparison):
        return _comparison(formula, _OPERATORS[formula.operator])
    if isinstance(formula, Not):
        operand = formula.operand
        if isinstance(operand, Atom):
            left = _outcome(operand.variable, operand.subscript)
            return rf"{left} \neq {_value(operand.value)}"
        if isinstance(operand, Comparison) and operand.operator == "=":
            return _comparison(operand, r" \neq ")
        if isinstance(operand, (Comparison, Not)):
            return rf"\lnot ({_formula(operand)})"
        return rf"\lnot {_formula(operand, _NOT)}"
    level, word = (_AND, r" \land ") if isinstance(formula, And) else (_OR, r" \lor ")
    text = word.join(_formula(f, level) for f in formula.operands)
    return f"({text})" if level < outer else text


def _comparison(comparison: Comparison, operator: str) -> str:
    left, right = comparison.left, comparison.right
    is_outcome = isinstance(right, PotentialOutcome)
    return (
        _outcome(left.variable, left.interventions)
        + operator
        + (_outcome(right.variable, right.interventions) if is_outcome else _value(right))
    )


def _outcome(variable: str, interventions: tuple[Intervention, ...]) -> str:
    name = _name(variable)
    if not interventions:
        return name
    if "_" in name:  # LaTeX does not accept two subscripts in a row
        name = f"{{{name}}}"
    return f"{name}_{{{', '.join(map(_intervention, interventions))}}}"


def _intervention(intervention: Intervention) -> str:
    if isinstance(intervention, Nested):
        return _outcome(intervention.variable, intervention.subscript)
    return f"{_name(intervention.variable)}={_value(intervention.value)}"


def _name(name: str) -> str:
    """X stays as it is, X1 gets a subscript, and longer names are set as one word."""
    if match := re.fullmatch(r"([A-Za-z])([0-9]*)", name):
        letter, digits = match.groups()
        return f"{letter}_{{{digits}}}" if digits else letter
    return rf"\mathit{{{name}}}" if re.fullmatch(r"[A-Za-z0-9]+", name) else _text(name)


def _value(value: Value) -> str:
    if isinstance(value, int):
        return str(value)
    if isinstance(value, Category):
        return _text(value.name)
    base = value.rstrip("'")
    return _name(base) + value[len(base) :] if base else _text(value)


def _text(text: str) -> str:
    escaped = "".join(_SPECIAL.get(c, c) for c in " ".join(text.split()))
    return rf"\text{{{escaped}}}"
