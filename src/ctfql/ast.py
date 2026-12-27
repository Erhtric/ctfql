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
    P(Y=1 or not X=0)       Query((Or((Atom("Y", 1), Not(Atom("X", 0)))),))
    P(..) - 1/2 * P(..)     Expression(((Fraction(1), q1), (Fraction(-1, 2), q2)))

A value is either a non-negative integer or a symbol (a string such as "x" or "x'"). A subscript
holds interventions: an `Assignment` sets a variable to a value, a `Nested` sets it to the
value it would take under another intervention.

The entries of a query and of its evidence are formulas: an `Atom`, or atoms combined with `And`,
`Or` and `Not`. Formulas keep the structure they were written with; the only rewriting is that an
`And` directly inside an `And` (or an `Or` inside an `Or`) is merged into it. In Python, `&`, `|`
and `~` combine formulas, and `+`, `-`, `*` and `/` combine queries into expressions.

Nodes are canonical: subscripts, operands, the entries of a query and its evidence are sorted, so
two nodes that differ only in the order of these parts are equal. An expression keeps its terms in
order of first appearance, but two expressions with the same terms compare equal.

Every node validates itself on construction and raises `ValueError` if it is malformed.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from numbers import Rational

__all__ = [
    "Assignment",
    "Nested",
    "Intervention",
    "Atom",
    "And",
    "Or",
    "Not",
    "Formula",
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
    duplicates = sorted(n for n, count in Counter(names).items() if count > 1)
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


class _Logical:
    """The operators `&`, `|` and `~`, shared by every formula."""

    __slots__ = ()

    def __and__(self, other: Formula) -> And:
        return And((self, other)) if isinstance(other, _Logical) else NotImplemented

    def __or__(self, other: Formula) -> Or:
        return Or((self, other)) if isinstance(other, _Logical) else NotImplemented

    def __invert__(self) -> Not:
        return Not(self)


@dataclass(frozen=True, slots=True)
class Atom(_Logical):
    """An atomic proposition `Y_{subscript}=value`; with an empty subscript, `Y=value`."""

    variable: str
    value: Value
    subscript: tuple[Intervention, ...] = ()

    def __post_init__(self) -> None:
        _check_name(self.variable, "Variable name")
        _check_value(self.value, f"Value of {self.variable}")
        _check_subscript(self.subscript, f"Subscript of {self.variable}", nested=True)
        object.__setattr__(self, "subscript", _sorted_subscript(self.subscript))


def _operands(kind: type[And] | type[Or], operands: object) -> tuple[Formula, ...]:
    """Check the operands of an `And` or `Or`, merge nested ones of the same kind, and sort."""
    if not isinstance(operands, tuple) or not all(isinstance(f, _Logical) for f in operands):
        raise ValueError(f"{kind.__name__} operands must be a tuple of formulas")
    if len(operands) < 2:
        raise ValueError(f"{kind.__name__} needs at least two operands")
    return tuple(sorted(_merge(kind, operands), key=_formula_key))


def _merge(kind: type[And] | type[Or], formulas: tuple[Formula, ...]) -> tuple[Formula, ...]:
    # Operands are already merged, so one level is enough.
    return tuple(g for f in formulas for g in (f.operands if isinstance(f, kind) else (f,)))


@dataclass(frozen=True, slots=True)
class And(_Logical):
    """A conjunction inside a formula: `X=0 and Z=1`."""

    operands: tuple[Formula, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "operands", _operands(And, self.operands))


@dataclass(frozen=True, slots=True)
class Or(_Logical):
    """A disjunction: `X=0 or Z=1`."""

    operands: tuple[Formula, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "operands", _operands(Or, self.operands))


@dataclass(frozen=True, slots=True)
class Not(_Logical):
    """A negation: `not X=0`."""

    operand: Formula

    def __post_init__(self) -> None:
        if not isinstance(self.operand, _Logical):
            raise ValueError(f"The operand of Not must be a formula, got {self.operand!r}")


Formula = Atom | And | Or | Not
"""An event: an atom, or atoms combined with `And`, `Or` and `Not`."""


def _formula_key(formula: Formula) -> tuple:
    # The leading number keeps keys of different kinds from being compared any further.
    if isinstance(formula, Atom):
        return (0, _atom_key(formula))
    if isinstance(formula, Not):
        return (1, _formula_key(formula.operand))
    kind = 2 if isinstance(formula, And) else 3
    return (kind, tuple(_formula_key(f) for f in formula.operands))


class _Linear:
    """The operators `+`, `-`, `*` and `/`, shared by `Query` and `Expression`."""

    __slots__ = ()

    def _terms(self) -> tuple[tuple[Fraction, Query], ...]:
        return self.terms if isinstance(self, Expression) else ((Fraction(1), self),)

    def _scaled(self, weight: Fraction) -> Expression:
        return Expression(tuple((weight * w, q) for w, q in self._terms()))

    def __add__(self, other: Node) -> Expression:
        if not isinstance(other, _Linear):
            return NotImplemented
        # Both sides are already valid, so only the weights of repeated queries need adding. This
        # keeps `sum` of many queries cheap: it skips the validation of every term at every step.
        merged = {q: w for w, q in self._terms()}
        for w, q in other._terms():
            merged[q] = merged.get(q, Fraction(0)) + w
        expression = object.__new__(Expression)
        object.__setattr__(expression, "terms", tuple((w, q) for q, w in merged.items() if w != 0))
        return expression

    def __radd__(self, other: object) -> Expression:
        # sum() starts from 0, the empty expression.
        if isinstance(other, int) and not isinstance(other, bool) and other == 0:
            return self if isinstance(self, Expression) else Expression(self._terms())
        return NotImplemented

    def __sub__(self, other: Node) -> Expression:
        return self + -other if isinstance(other, _Linear) else NotImplemented

    def __neg__(self) -> Expression:
        return self._scaled(Fraction(-1))

    def __mul__(self, weight: float | Fraction) -> Expression:
        if not isinstance(weight, (Rational, float)):
            return NotImplemented
        return self._scaled(_weight(weight))

    __rmul__ = __mul__

    def __truediv__(self, divisor: float | Fraction) -> Expression:
        if not isinstance(divisor, (Rational, float)):
            return NotImplemented
        return self._scaled(1 / _weight(divisor))


@dataclass(frozen=True, slots=True)
class Query(_Linear):
    """A conjunction of formulas with optional evidence: `P(formula, ... | formula, ...)`.

    The entries of `atoms` and `evidence` are plain `Atom`s unless the query uses `or` or `not`. A
    top-level `And` is split into its operands, so `P(A and B)` equals `P(A, B)`.

    Evidence may be counterfactual (`P(Y_{X=1}=1 | Y_{X=0}=0)`). Each target (a variable with its
    subscript) may appear only once among the plain atoms of the evidence.
    """

    atoms: tuple[Formula, ...]
    evidence: tuple[Formula, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.atoms, tuple) or not self.atoms:
            raise ValueError("A query needs at least one atom")
        if not isinstance(self.evidence, tuple) or not all(
            isinstance(f, _Logical) for f in self.atoms + self.evidence
        ):
            raise ValueError("Query atoms and evidence must be tuples of formulas")
        atoms, evidence = _merge(And, self.atoms), _merge(And, self.evidence)
        seen: set[tuple[str, tuple[Intervention, ...]]] = set()
        repeated: set[str] = set()
        for e in evidence:
            if not isinstance(e, Atom):
                continue
            target = (e.variable, e.subscript)  # subscripts are already sorted
            if target in seen:
                repeated.add(e.variable)
            seen.add(target)
        if repeated:
            raise ValueError(f"Evidence on {sorted(repeated)} given more than once")
        object.__setattr__(self, "atoms", tuple(sorted(atoms, key=_formula_key)))
        object.__setattr__(self, "evidence", tuple(sorted(evidence, key=_formula_key)))


def _weight(weight: object) -> Fraction:
    if isinstance(weight, Rational) and not isinstance(weight, bool):
        return Fraction(weight)
    if isinstance(weight, float) and math.isfinite(weight):
        # Read the float as the decimal it prints as: 0.1 is 1/10, not 3602879701896397/2**55.
        return Fraction(repr(weight))
    raise ValueError(f"A weight must be a finite number, got {weight!r}")


@dataclass(frozen=True, slots=True, eq=False)
class Expression(_Linear):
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
