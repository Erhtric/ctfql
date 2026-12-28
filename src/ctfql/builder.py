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
    >>> format(P(Y.subscript(X.equals(1)).greater_than(Y)))
    'P(Y_{}<Y_{X=1})'
    >>> format(P(Y, given=X))
    'P(Y | X)'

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
    PotentialOutcome,
    Query,
    _check_name,
    _Comparable,
    _Linear,
    _sum,
)

__all__ = ["P", "PotentialOutcome", "Variable", "sum_over", "variables"]


@dataclass(frozen=True, slots=True)
class Variable(_Comparable):
    """A variable name from which atoms, comparisons and potential outcomes are built."""

    name: str

    def __post_init__(self) -> None:
        _check_name(self.name, "Variable name")

    def _outcome(self) -> PotentialOutcome:
        return PotentialOutcome(self.name)

    def subscript(self, *interventions: Atom | PotentialOutcome) -> PotentialOutcome:
        """The potential outcome `Y_{...}`.

        Each intervention is either an atom without a subscript (`X.equals(1)`, for `Y_{X=1}`) or a
        potential outcome (`M.subscript(X.equals(0))`, for `Y_{M_{X=0}}`).

        Raises:
            ValueError: If there are no interventions, or one of them is not of these forms.
        """
        if not interventions:
            raise ValueError(
                f"Subscript of {self.name} needs at least one intervention"
            )
        return PotentialOutcome(
            self.name, tuple(_intervention(i) for i in interventions)
        )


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


Entry = Formula | Variable | PotentialOutcome


def P(
    *events: Entry, given: Entry | Iterable[Entry] = (), source: str | None = None
) -> Query:
    """The query `P(event, ... | given, ...)`, or `P_{source}(...)` with a `source`.

    `given` is one formula or several. A variable or potential outcome without a value is free:
    `P(Y, given=X)` is `P(Y | X)`.
    """
    evidence = (given,) if isinstance(given, Entry) else tuple(given)
    return Query(tuple(map(_entry, events)), tuple(map(_entry, evidence)), source)


def _entry(item: Entry) -> Formula | PotentialOutcome:
    return item._outcome() if isinstance(item, _Comparable) else item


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
        if (
            not isinstance(binding, Atom)
            or binding.subscript
            or not isinstance(binding.value, str)
        ):
            raise ValueError(
                f"A sum needs atoms with a symbol, such as M.equals('m'); got {binding!r}"
            )
    if not isinstance(of, _Linear):
        raise ValueError(f"A sum needs a query or an expression to add up, got {of!r}")
    return _sum(tuple(Assignment(b.variable, b.value) for b in bindings), of)
