"""Build syntax-tree nodes from Python objects instead of text.

    >>> from ctfql import P, format, variables
    >>> X, Y, M = variables("X", "Y", "M")
    >>> y1 = Y.subscript(X.equals(1)).equals(1)
    >>> y0 = Y.subscript(X.equals(0)).equals(1)
    >>> format(P(y1) - P(y0))
    'P(Y_{X=1}=1) - P(Y_{X=0}=1)'
    >>> format(P(y1 | ~y0, given=X.equals(0)))
    'P(Y_{X=1}=1 or not Y_{X=0}=1 | X=0)'
    >>> format(P(Y.subscript(M.subscript(X.equals(0))).equals(1)))
    'P(Y_{M_{X=0}}=1)'

A `Variable` is only a name. Domains, cardinalities and models belong to the consuming library.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from .ast import (
    Assignment,
    Atom,
    Expression,
    Factor,
    Formula,
    Intervention,
    Nested,
    Query,
    Value,
    _check_name,
    _check_subscript,
    _Linear,
    _sorted_subscript,
    _sum,
)

__all__ = ["P", "PotentialOutcome", "Variable", "sum_over", "variables"]


@dataclass(frozen=True, slots=True)
class Variable:
    """A variable name from which atoms and potential outcomes are built."""

    name: str

    def __post_init__(self) -> None:
        _check_name(self.name, "Variable name")

    def equals(self, value: Value) -> Atom:
        """The atom `Y=value`."""
        return Atom(self.name, value)

    def subscript(self, *interventions: Atom | PotentialOutcome) -> PotentialOutcome:
        """The potential outcome `Y_{...}`.

        Each intervention is either an atom without a subscript (`X.equals(1)`, for `Y_{X=1}`) or a
        potential outcome (`M.subscript(X.equals(0))`, for `Y_{M_{X=0}}`).

        Raises:
            ValueError: If there are no interventions, or one of them is not of these forms.
        """
        return PotentialOutcome(self.name, tuple(_intervention(i) for i in interventions))


@dataclass(frozen=True, slots=True)
class PotentialOutcome:
    """A variable under interventions, `Y_{X=1}`. Give it a value with `equals` to get an atom."""

    variable: str
    interventions: tuple[Intervention, ...]

    def __post_init__(self) -> None:
        _check_name(self.variable, "Variable name")
        _check_subscript(self.interventions, f"Subscript of {self.variable}", nested=True)
        if not self.interventions:
            raise ValueError(f"Subscript of {self.variable} needs at least one intervention")
        object.__setattr__(self, "interventions", _sorted_subscript(self.interventions))

    def equals(self, value: Value) -> Atom:
        """The atom `Y_{...}=value`."""
        return Atom(self.variable, value, self.interventions)


def _intervention(item: object) -> Intervention:
    if isinstance(item, PotentialOutcome):
        return Nested(item.variable, item.interventions)
    if isinstance(item, Atom) and not item.subscript:
        return Assignment(item.variable, item.value)
    raise ValueError(
        "An intervention must be an atom without a subscript, such as X.equals(1), or a potential "
        f"outcome, such as M.subscript(X.equals(0)); got {item!r}"
    )


def variables(*names: str) -> tuple[Variable, ...]:
    """Create several variables: `X, Y = variables("X", "Y")`."""
    return tuple(Variable(name) for name in names)


def P(
    *events: Formula, given: Formula | Iterable[Formula] = (), source: str | None = None
) -> Query:
    """The query `P(event, ... | given, ...)`, or `P_{source}(...)` with a `source`.

    `given` is one formula or several.
    """
    return Query(events, (given,) if isinstance(given, Formula) else tuple(given), source)


def sum_over(*bindings: Atom, of: Factor) -> Expression:
    """The sum of an expression over the values of variables.

    Each binding is an atom that gives a variable a symbol, to be used inside `of`:

        >>> from ctfql import P, format, sum_over, variables
        >>> Y, Z = variables("Y", "Z")
        >>> z = Z.equals("z")
        >>> format(sum_over(z, of=P(Y.equals(1), given=z) * P(z)))
        'sum_{Z=z} P(Y=1 | Z=z) * P(Z=z)'

    Raises:
        ValueError: If a binding is not of this form, or there are none.
    """
    for binding in bindings:
        if not isinstance(binding, Atom) or binding.subscript or isinstance(binding.value, int):
            raise ValueError(
                f"A sum needs atoms with a symbol, such as M.equals('m'); got {binding!r}"
            )
    if not isinstance(of, _Linear):
        raise ValueError(f"A sum needs a query or an expression to add up, got {of!r}")
    return _sum(tuple(Assignment(b.variable, b.value) for b in bindings), of)
