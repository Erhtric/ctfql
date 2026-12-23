"""The neutral syntax tree produced by the parser.

The nodes are frozen dataclasses that hold only strings, integers, fractions and tuples. That
makes them hashable and free of any library's object model. An adapter in each consuming
library converts them into its own objects.

    Y_{X=0, M_{X=1}}=1      Atom("Y", 1, (
                                Nested("M", (Assignment("X", 1),)),
                                Assignment("X", 0),
                            ))
    P(Y=1 | X=0)            Query((Atom("Y", 1),), evidence=(Atom("X", 0),))
    P(Y_{X=x}=y)            Query((Atom("Y", "y", (Assignment("X", "x"),)),))
    P(..) - 1/2 * P(..)     Expression(((Fraction(1), q1), (Fraction(-1, 2), q2)))

A value is either a non-negative integer or a symbol (a string such as "x" or "x'"). A subscript
holds interventions: an `Assignment` sets a variable to a value, a `Nested` sets it to the
value it would take under another intervention.

Nodes are canonical: subscripts, the atoms of a query and its evidence are sorted, so two
nodes that differ only in the order of these parts are equal. An expression keeps its terms in
order of first appearance, but two expressions with the same terms compare equal.

Every node validates itself on construction and raises `ValueError` if it is malformed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from numbers import Rational

__all__ = [
    "Assignment",
    "Nested",
    "Intervention",
    "Atom",
    "Query",
    "Expression",
    "Node",
    "Value",
]

Value = int | str
"""The value of a variable: a non-negative integer, or a symbol such as "x" or "x'"."""


def _check_name(name: object, what: str) -> None:
    if not isinstance(name, str) or not name or "`" in name:
        raise ValueError(f"{what} must be a non-empty string without backticks, got {name!r}")


def _check_value(value: object, what: str) -> None:
    if isinstance(value, str):
        if value and "`" not in value:
            return
    elif isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return
    raise ValueError(
        f"{what} must be a non-negative integer or a non-empty symbol without backticks, "
        f"got {value!r}"
    )


def _check_subscript(subscript: tuple[Intervention, ...], what: str, nested: bool) -> None:
    """Check a subscript; `nested` says whether it may hold `Nested` interventions."""
    if not isinstance(subscript, tuple) or not all(
        isinstance(a, (Assignment, Nested)) for a in subscript
    ):
        kinds = "Assignment or Nested" if nested else "Assignment"
        raise ValueError(f"{what} must be a tuple of {kinds}")
    if not nested and any(isinstance(a, Nested) for a in subscript):
        raise ValueError("Only one level of nested interventions is supported")
    names = [a.variable for a in subscript]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise ValueError(f"{what} intervenes on {duplicates} more than once")


# Sort keys. Integers come before symbols, and assignments before nested interventions, so that
# keys of different kinds never compare an int with a str.


def _value_key(value: Value) -> tuple:
    return (1, 0, value) if isinstance(value, str) else (0, value, "")


def _subscript_key(subscript: tuple[Intervention, ...]) -> tuple:
    return tuple(
        (a.variable, 1, (0, 0, ""), _subscript_key(a.subscript))
        if isinstance(a, Nested)
        else (a.variable, 0, _value_key(a.value), ())
        for a in subscript
    )


def _atom_key(atom: Atom) -> tuple:
    return (atom.variable, _subscript_key(atom.subscript), _value_key(atom.value))


def _sorted_subscript(subscript: tuple[Intervention, ...]) -> tuple[Intervention, ...]:
    # Variables in a subscript are unique, so the name alone fixes the order.
    return tuple(sorted(subscript, key=lambda a: a.variable))


@dataclass(frozen=True, slots=True)
class Assignment:
    """An intervention that sets a variable to a value: `X=1` or `X=x`."""

    variable: str
    value: Value

    def __post_init__(self) -> None:
        _check_name(self.variable, "Variable name")
        _check_value(self.value, f"Intervention value of {self.variable}")


@dataclass(frozen=True, slots=True)
class Nested:
    """A nested intervention: `M_{X=0}` in `Y_{M_{X=0}}` sets M to the value it takes under X=0.

    Its subscript must be non-empty and hold only `Assignment`s (one level of nesting).
    """

    variable: str
    subscript: tuple[Assignment, ...]

    def __post_init__(self) -> None:
        _check_name(self.variable, "Variable name")
        _check_subscript(self.subscript, f"Subscript of {self.variable}", nested=False)
        if not self.subscript:
            raise ValueError(f"Nested intervention on {self.variable} needs a non-empty subscript")
        object.__setattr__(self, "subscript", _sorted_subscript(self.subscript))


Intervention = Assignment | Nested
"""One entry of a subscript."""


@dataclass(frozen=True, slots=True)
class Atom:
    """An atomic proposition `Y_{subscript}=value`; with an empty subscript, `Y=value`."""

    variable: str
    value: Value
    subscript: tuple[Intervention, ...] = ()

    def __post_init__(self) -> None:
        _check_name(self.variable, "Variable name")
        _check_value(self.value, f"Value of {self.variable}")
        _check_subscript(self.subscript, f"Subscript of {self.variable}", nested=True)
        object.__setattr__(self, "subscript", _sorted_subscript(self.subscript))


@dataclass(frozen=True, slots=True)
class Query:
    """A conjunction of atoms with optional evidence: `P(atom, ... | atom, ...)`.

    Evidence atoms may be counterfactual (`P(Y_{X=1}=1 | Y_{X=0}=0)`). Each target (a variable
    with its subscript) may appear in the evidence only once.
    """

    atoms: tuple[Atom, ...]
    evidence: tuple[Atom, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.atoms, tuple) or not self.atoms:
            raise ValueError("A query needs at least one atom")
        if not isinstance(self.evidence, tuple) or not all(
            isinstance(a, Atom) for a in self.atoms + self.evidence
        ):
            raise ValueError("Query atoms and evidence must be tuples of Atom")
        seen: set[tuple[str, tuple[Intervention, ...]]] = set()
        repeated: set[str] = set()
        for e in self.evidence:
            target = (e.variable, e.subscript)  # subscripts are already sorted
            if target in seen:
                repeated.add(e.variable)
            seen.add(target)
        if repeated:
            raise ValueError(f"Evidence on {sorted(repeated)} given more than once")
        object.__setattr__(self, "atoms", tuple(sorted(self.atoms, key=_atom_key)))
        object.__setattr__(self, "evidence", tuple(sorted(self.evidence, key=_atom_key)))


def _weight(weight: object) -> Fraction:
    if isinstance(weight, Rational) and not isinstance(weight, bool):
        return Fraction(weight)
    if isinstance(weight, float) and math.isfinite(weight):
        # Read the float as the decimal it prints as: 0.1 is 1/10, not 3602879701896397/2**55.
        return Fraction(repr(weight))
    raise ValueError(f"A weight must be a finite number, got {weight!r}")


@dataclass(frozen=True, slots=True, eq=False)
class Expression:
    """A linear combination of queries: `w_1 * P(...) + w_2 * P(...) + ...`.

    Weights are exact `Fraction`s; ints, floats and fractions are accepted, and a float is read as
    the decimal it prints as (0.1 is 1/10). Weights of repeated queries are added and zero weights
    are dropped, so `terms` lists each query at most once, in order of first appearance. Equality
    and hashing ignore that order. The empty expression stands for the constant 0.
    """

    terms: tuple[tuple[Fraction, Query], ...]

    def __post_init__(self) -> None:
        if not isinstance(self.terms, tuple):
            raise ValueError("Expression terms must be a tuple of (weight, Query) pairs")
        merged: dict[Query, Fraction] = {}
        for term in self.terms:
            if not isinstance(term, tuple) or len(term) != 2 or not isinstance(term[1], Query):
                raise ValueError(f"Each term must be a (weight, Query) pair, got {term!r}")
            weight, query = term
            merged[query] = merged.get(query, Fraction(0)) + _weight(weight)
        object.__setattr__(self, "terms", tuple((w, q) for q, w in merged.items() if w != 0))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Expression):
            return NotImplemented
        return frozenset(self.terms) == frozenset(other.terms)

    def __hash__(self) -> int:
        return hash(frozenset(self.terms))


Node = Query | Expression
"""Any top-level result of `ctfql.parse`."""
