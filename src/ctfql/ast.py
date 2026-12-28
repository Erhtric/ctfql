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
    P(Y | X)                Query((PotentialOutcome("Y"),), evidence=(PotentialOutcome("X"),))
    P(Y>=2)                 Query((Comparison(PotentialOutcome("Y"), ">=", 2),))
    P(S="low")              Query((Atom("S", Category("low")),))
    P(..) - 1/2 * P(..)     Expression(((Fraction(1), q1), (Fraction(-1, 2), q2)))
    P(..) * P(..)           Expression(((Fraction(1), Product((q1, q2))),))
    P(..) / P(..)           Expression(((Fraction(1), Ratio(q1, q2)),))
    sum_{M=m} P(..)         Expression(((Fraction(1), Sum((Assignment("M", "m"),), q)),))

A value is a non-negative integer, a symbol (a string such as "x" or "x'") that stands for some
value, or a `Category`, which is a value that is a word. A subscript holds interventions: an
`Assignment` sets a variable to a value, a `Nested` sets it to the value it would take under another
intervention.

The entries of a query and of its evidence are formulas: an `Atom`, a `Comparison`, or these
combined with `And`, `Or` and `Not`. An entry can also be a `PotentialOutcome`, a variable without a
value: `P(Y | X)` is the whole conditional distribution instead of one probability.

Formulas keep the structure they were written with; the only rewriting is that an `And` directly
inside an `And` (or an `Or` inside an `Or`) is merged into it, and that comparisons between outcomes
are turned around to use `<`, `<=` or `=`. In Python, `&`, `|` and `~` combine formulas, and `+`,
`-`, `*` and `/` combine queries into expressions.

An `Expression` adds up weighted terms: queries, or products, ratios and sums over the values of a
variable. This is enough to hold the formulas that identification algorithms return. No algebra is
done on them beyond adding the weights of equal terms and moving weights to the outermost
expression.

Nodes are canonical: subscripts, operands, factors, the entries of a query and its evidence are
sorted, so two nodes that differ only in the order of these parts are equal. An expression
keeps its terms in order of first appearance, but two expressions with the same terms compare equal.

Every node validates itself on construction and raises `ValueError` if it is malformed.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from numbers import Rational

__all__ = [
    "Assignment",
    "Nested",
    "Intervention",
    "Atom",
    "Category",
    "Comparison",
    "PotentialOutcome",
    "And",
    "Or",
    "Not",
    "Formula",
    "Query",
    "Product",
    "Ratio",
    "Sum",
    "Term",
    "Factor",
    "Expression",
    "Node",
    "Value",
]


def _check_name(name: object, what: str) -> None:
    if not isinstance(name, str) or not name or "`" in name:
        raise ValueError(
            f"{what} must be a non-empty string without backticks, got {name!r}"
        )


@dataclass(frozen=True, slots=True)
class Category:
    """Within a string, we assume that an assignemnt involving a substring
    delimited by "" is a label denoting a category in the domain of the variable.
    For instance, `"low"` in `S="low"`.

    Unlike a symbol, which stands for some value, a category is itself a value
    of the variable.
    """

    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name or '"' in self.name:
            raise ValueError(
                f"A category must be a non-empty string without double quotes, got {self.name!r}"
            )


Value = int | str | Category
"""The value of a variable: a non-negative integer, a symbol such as "x", or a `Category`."""


def _check_value(value: object, what: str) -> None:
    if isinstance(value, Category):
        return
    if isinstance(value, str):
        if value and "`" not in value:
            return
    elif isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return
    raise ValueError(
        f"{what} must be a non-negative integer, a non-empty symbol without backticks or a "
        f"Category, got {value!r}"
    )


def _check_subscript(
    subscript: tuple[Intervention, ...], what: str, nested: bool
) -> None:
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


# Sort keys rules:
# Integers come before symbols
# Symbols before categories
# Assignments before nested interventions, so that keys of different kinds never compare
# an int with a str.


def _value_key(value: Value) -> tuple:
    if isinstance(value, Category):
        return (2, 0, value.name)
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
    """Within string, an intervention that sets a variable to a value: `X=1` or `X=x`."""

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
            raise ValueError(
                f"Nested intervention on {self.variable} needs a non-empty subscript"
            )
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


class _Comparable:
    """The methods that turn a variable, with or without interventions, into an event."""

    __slots__ = ()

    def _outcome(self) -> PotentialOutcome:
        raise NotImplementedError

    def equals(self, other: Value | _Comparable) -> Atom | Comparison:
        """The atom `Y=value`, or the comparison `Y_{X=1}=Y_{X=0}` with another outcome."""
        outcome = self._outcome()
        if isinstance(other, _Comparable):
            return Comparison(outcome, "=", other._outcome())
        return Atom(outcome.variable, other, outcome.interventions)

    def less_than(self, other: Value | _Comparable) -> Comparison:
        """`Y<other`, where `other` is a value, a variable or a potential outcome."""
        return self._compare("<", other)

    def at_most(self, other: Value | _Comparable) -> Comparison:
        """`Y<=other`, where `other` is a value, a variable or a potential outcome."""
        return self._compare("<=", other)

    def greater_than(self, other: Value | _Comparable) -> Comparison:
        """`Y>other`, where `other` is a value, a variable or a potential outcome."""
        return self._compare(">", other)

    def at_least(self, other: Value | _Comparable) -> Comparison:
        """`Y>=other`, where `other` is a value, a variable or a potential outcome."""
        return self._compare(">=", other)

    def _compare(self, operator: str, other: Value | _Comparable) -> Comparison:
        right = other._outcome() if isinstance(other, _Comparable) else other
        return Comparison(self._outcome(), operator, right)


@dataclass(frozen=True, slots=True)
class PotentialOutcome(_Comparable):
    """A variable under interventions, `Y_{X=1}`, or under none, `Y_{}`.
    In particular, it can be found under the name Counterfactual Variable as it is
    a Random Variable appearing in a model that has been intervened on.
    """

    variable: str
    interventions: tuple[Intervention, ...] = ()

    def __post_init__(self) -> None:
        _check_name(self.variable, "Variable name")
        _check_subscript(
            self.interventions, f"Subscript of {self.variable}", nested=True
        )
        object.__setattr__(self, "interventions", _sorted_subscript(self.interventions))

    def _outcome(self) -> PotentialOutcome:
        return self


_FLIPPED = {"=": "=", "<": ">", "<=": ">=", ">": "<", ">=": "<="}


@dataclass(frozen=True, slots=True)
class Comparison(_Logical):
    """An outcome compared with a value, `Y>=2`, or with another outcome, `Y_{X=0}<Y_{X=1}`.

    `operator` is "<", "<=", ">" or ">=", or "=" between two outcomes. An outcome equal to a value
    is an `Atom`, and "!=" is the `Not` of an equality.

    Between two outcomes, ">" and ">=" are turned around, and the sides of "=" are sorted. So
    `Y_{X=1}>Y_{X=0}` and `Y_{X=0}<Y_{X=1}` are equal.
    """

    left: PotentialOutcome
    operator: str
    right: PotentialOutcome | Value

    def __post_init__(self) -> None:
        if not isinstance(self.left, PotentialOutcome):
            raise ValueError(
                f"The left of a comparison must be a PotentialOutcome, got {self.left!r}"
            )
        if not isinstance(self.operator, str) or self.operator not in _FLIPPED:
            raise ValueError(
                f"A comparison operator must be one of {', '.join(_FLIPPED)}, got {self.operator!r}"
            )
        if not isinstance(self.right, PotentialOutcome):
            _check_value(self.right, f"The value compared with {self.left.variable}")
            if self.operator == "=":
                raise ValueError(
                    "Use an Atom to say that a variable is equal to a value"
                )
            return
        swap = self.operator in (">", ">=")
        if self.operator == "=":
            swap = _outcome_key(self.right) < _outcome_key(self.left)
        if swap:
            left, right = self.right, self.left
            object.__setattr__(self, "left", left)
            object.__setattr__(self, "operator", _FLIPPED[self.operator])
            object.__setattr__(self, "right", right)


def _outcome_key(outcome: PotentialOutcome) -> tuple:
    return (outcome.variable, _subscript_key(outcome.interventions))


def _operands(kind: type[And] | type[Or], operands: object) -> tuple[Formula, ...]:
    """Check the operands of an `And` or `Or`, merge nested ones of the same kind, and sort."""
    if not isinstance(operands, tuple) or not all(
        isinstance(f, _Logical) for f in operands
    ):
        raise ValueError(f"{kind.__name__} operands must be a tuple of formulas")
    if len(operands) < 2:
        raise ValueError(f"{kind.__name__} needs at least two operands")
    return tuple(sorted(_merge(kind, operands), key=_formula_key))


def _merge(
    kind: type[And] | type[Or], formulas: tuple[Formula, ...]
) -> tuple[Formula, ...]:
    # Operands are already merged, so one level is enough.
    return tuple(
        g for f in formulas for g in (f.operands if isinstance(f, kind) else (f,))
    )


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
            raise ValueError(
                f"The operand of Not must be a formula, got {self.operand!r}"
            )


Formula = Atom | Comparison | And | Or | Not
"""An event: an atom or a comparison, or these combined with `And`, `Or` and `Not`."""


def _formula_key(formula: Formula | PotentialOutcome) -> tuple:
    # The leading number keeps keys of different kinds from being compared any further.
    if isinstance(formula, Atom):
        return (0, _atom_key(formula))
    if isinstance(formula, PotentialOutcome):  # before the atoms of the same variable
        return (0, (*_outcome_key(formula), (-1, 0, "")))
    if isinstance(formula, Not):
        return (1, _formula_key(formula.operand))
    if isinstance(formula, Comparison):
        right = formula.right
        is_outcome = isinstance(right, PotentialOutcome)
        right_key = _outcome_key(right) if is_outcome else _value_key(right)
        return (4, _outcome_key(formula.left), formula.operator, is_outcome, right_key)
    kind = 2 if isinstance(formula, And) else 3
    return (kind, tuple(_formula_key(f) for f in formula.operands))


class _Linear:
    """The operators `+`, `-`, `*` and `/`, shared by expressions and everything they hold."""

    __slots__ = ()

    def _terms(self) -> tuple[tuple[Fraction, Term], ...]:
        return self.terms if isinstance(self, Expression) else ((Fraction(1), self),)

    def _scaled(self, weight: Fraction) -> Expression:
        return Expression(tuple((weight * w, t) for w, t in self._terms()))

    def __add__(self, other: Node | Term | float | Fraction) -> Expression:
        if _is_number(other):
            other = _constant(other)
        if not isinstance(other, _Linear):
            return NotImplemented
        # Both sides are already valid, so only the weights of repeated terms need adding. This
        # keeps `sum` of many queries cheap: it skips the validation of every term at every step.
        merged = {t: w for w, t in self._terms()}
        for w, t in other._terms():
            merged[t] = merged.get(t, Fraction(0)) + w
        expression = object.__new__(Expression)
        object.__setattr__(
            expression, "terms", tuple((w, t) for t, w in merged.items() if w != 0)
        )
        return expression

    def __radd__(self, other: float | Fraction) -> Expression:
        if not _is_number(other):
            return NotImplemented
        if other == 0 and isinstance(self, Expression):  # sum() starts from 0
            return self
        return _constant(other) + self

    def __sub__(self, other: Node | Term | float | Fraction) -> Expression:
        if _is_number(other):
            other = _constant(other)
        return self + -other if isinstance(other, _Linear) else NotImplemented

    def __rsub__(self, other: float | Fraction) -> Expression:
        return _constant(other) - self if _is_number(other) else NotImplemented

    def __neg__(self) -> Expression:
        return self._scaled(Fraction(-1))

    def __mul__(self, other: Node | Term | float | Fraction) -> Expression:
        if isinstance(other, (Rational, float)):
            return self._scaled(_weight(other))
        return (
            _multiply((self, other)) if isinstance(other, _Linear) else NotImplemented
        )

    __rmul__ = __mul__

    def __truediv__(self, other: Node | Term | float | Fraction) -> Expression:
        if isinstance(other, (Rational, float)):
            return self._scaled(1 / _weight(other))
        return _divide(self, other) if isinstance(other, _Linear) else NotImplemented

    def __rtruediv__(self, other: float | Fraction) -> Expression:
        return _divide(_constant(other), self) if _is_number(other) else NotImplemented


@dataclass(frozen=True, slots=True)
class Query(_Linear):
    """A conjunction of formulas with optional evidence: `P(formula, ... | formula, ...)`.

    The entries of `atoms` and `evidence` are plain `Atom`s unless the query uses `or`, `not` or
    comparisons, or has free variables, which are `PotentialOutcome`s. A top-level `And` is split
    into its operands, so `P(A and B)` equals `P(A, B)`.

    Evidence may be counterfactual (`P(Y_{X=1}=1 | Y_{X=0}=0)`). Each target (a variable with its
    subscript) may appear only once among the plain atoms and free variables of the evidence.

    `source` names the distribution the probability is taken from (`P_{trial}(...)`), for formulas
    that combine several. It is None when the query does not say.
    """

    atoms: tuple[Formula | PotentialOutcome, ...]
    evidence: tuple[Formula | PotentialOutcome, ...] = ()
    source: str | None = None

    def __post_init__(self) -> None:
        if self.source is not None:
            _check_name(self.source, "Source")
        if not isinstance(self.atoms, tuple) or not self.atoms:
            raise ValueError("A query needs at least one atom")
        if not isinstance(self.evidence, tuple) or not all(
            isinstance(f, (_Logical, PotentialOutcome))
            for f in self.atoms + self.evidence
        ):
            raise ValueError("Query atoms and evidence must be tuples of formulas")
        atoms, evidence = _merge(And, self.atoms), _merge(And, self.evidence)
        seen: set[tuple[str, tuple[Intervention, ...]]] = set()
        repeated: set[str] = set()
        for e in evidence:
            target = _target(e)
            if target is None:
                continue
            if target in seen:
                repeated.add(e.variable)
            seen.add(target)
        if repeated:
            raise ValueError(f"Evidence on {sorted(repeated)} given more than once")
        object.__setattr__(self, "atoms", tuple(sorted(atoms, key=_formula_key)))
        object.__setattr__(self, "evidence", tuple(sorted(evidence, key=_formula_key)))


def _target(
    entry: Formula | PotentialOutcome,
) -> tuple[str, tuple[Intervention, ...]] | None:
    """The variable and subscript of an atom or free variable, None for other formulas."""
    if isinstance(entry, Atom):
        return (entry.variable, entry.subscript)
    if isinstance(entry, PotentialOutcome):
        return (entry.variable, entry.interventions)
    return None


def _weight(weight: object) -> Fraction:
    if isinstance(weight, Rational) and not isinstance(weight, bool):
        return Fraction(weight)
    if isinstance(weight, float) and math.isfinite(weight):
        # Read the float as the decimal it prints as: 0.1 is 1/10, not 3602879701896397/2**55.
        return Fraction(repr(weight))
    raise ValueError(f"A weight must be a finite number, got {weight!r}")


def _is_number(value: object) -> bool:
    return isinstance(value, (Rational, float)) and not isinstance(value, bool)


def _factor(value: object, what: str) -> Factor:
    """Check a part of a product, ratio or sum.

    Weights belong to the expression around it, so an `Expression` must have at least two terms. One
    with a single term of weight 1 is replaced by that term.
    """
    if not isinstance(value, _Linear):
        raise ValueError(
            f"{what} must be a query or a combination of queries, got {value!r}"
        )
    if isinstance(value, Expression) and len(value.terms) < 2:
        if not value.terms or value.terms[0][0] != 1:
            raise ValueError(
                f"{what} cannot be a constant or have a weight of its own: "
                "combine expressions with *, / and sum_over, which move weights outside"
            )
        return value.terms[0][1]
    return value


@dataclass(frozen=True, slots=True)
class Product(_Linear):
    """A product, `P(...) * P(...)`. The product of no factors, `Product(())`, is the constant 1.

    Factors are sorted, and a product directly inside a product is merged into it. Products of
    expressions are not expanded.
    """

    factors: tuple[Factor, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.factors, tuple):
            raise ValueError("Product factors must be a tuple")
        checked = (_factor(f, "A factor") for f in self.factors)
        factors = [
            g for f in checked for g in (f.factors if isinstance(f, Product) else (f,))
        ]
        if len(factors) == 1:
            raise ValueError(
                "Product needs at least two factors, or none for the constant 1"
            )
        object.__setattr__(self, "factors", tuple(sorted(factors, key=_term_key)))


@dataclass(frozen=True, slots=True)
class Ratio(_Linear):
    """A quotient, `P(...) / P(...)`. Nothing is cancelled."""

    numerator: Factor
    denominator: Factor

    def __post_init__(self) -> None:
        object.__setattr__(self, "numerator", _factor(self.numerator, "The numerator"))
        denominator = _factor(self.denominator, "The denominator")
        if denominator == _ONE:
            raise ValueError(
                "The denominator cannot be a constant: use a weight instead"
            )
        object.__setattr__(self, "denominator", denominator)


@dataclass(frozen=True, slots=True)
class Sum(_Linear):
    """A sum over the values of variables: `sum_{M=m} P(Y=y | M=m) * P(M=m)`.

    Each binding is an `Assignment` whose value is a symbol. `M=m` lets the symbol m run over every
    value of M, and m stands for that value inside `body`. A sum in the body may bind the same
    symbol again, which hides the outer one there.

    Bindings are sorted, and a sum directly inside a sum is merged into it unless they share a
    symbol. The names of the symbols count: sums that differ only in them are not equal.
    """

    bindings: tuple[Assignment, ...]
    body: Factor

    def __post_init__(self) -> None:
        if not isinstance(self.bindings, tuple) or not self.bindings:
            raise ValueError("Sum needs at least one binding")
        if not all(
            isinstance(b, Assignment) and isinstance(b.value, str)
            for b in self.bindings
        ):
            raise ValueError(
                "Sum bindings must be Assignments of a symbol, such as M=m"
            )
        bindings, body = self.bindings, _factor(self.body, "The body of a sum")
        symbols = {b.value for b in bindings}
        if len(symbols) < len(bindings):
            raise ValueError("Sum binds the same symbol more than once")
        if isinstance(body, Sum) and symbols.isdisjoint(b.value for b in body.bindings):
            bindings, body = bindings + body.bindings, body.body
        ordered = tuple(sorted(bindings, key=lambda b: (b.variable, b.value)))
        object.__setattr__(self, "bindings", ordered)
        object.__setattr__(self, "body", body)


@dataclass(frozen=True, slots=True, eq=False)
class Expression(_Linear):
    """A linear combination of terms: `w_1 * P(...) + w_2 * P(...) + ...`.

    A term is a `Query`, or a `Product`, `Ratio` or `Sum` made of queries. A constant c is the term
    `(c, Product(()))`.

    Weights are exact `Fraction`s; ints, floats and fractions are accepted, and a float is read as
    the decimal it prints as (0.1 is 1/10). Weights of repeated terms are added and zero weights
    are dropped, so `terms` lists each term at most once, in order of first appearance. Equality
    and hashing ignore that order. The empty expression stands for the constant 0.
    """

    terms: tuple[tuple[Fraction, Term], ...]

    def __post_init__(self) -> None:
        if not isinstance(self.terms, tuple):
            raise ValueError(
                "Expression terms must be a tuple of (weight, Query) pairs"
            )
        merged: dict[Term, Fraction] = {}
        for entry in self.terms:
            if (
                not isinstance(entry, tuple)
                or len(entry) != 2
                or not isinstance(entry[1], Term)
            ):
                raise ValueError(
                    "Each term must be a (weight, Query) pair, or have a Product, Ratio or Sum in "
                    f"place of the Query, got {entry!r}"
                )
            weight, term = entry
            merged[term] = merged.get(term, Fraction(0)) + _weight(weight)
        object.__setattr__(
            self, "terms", tuple((w, t) for t, w in merged.items() if w != 0)
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Expression):
            return NotImplemented
        return frozenset(self.terms) == frozenset(other.terms)

    def __hash__(self) -> int:
        return hash(frozenset(self.terms))


Term = Query | Product | Ratio | Sum
"""What an `Expression` adds up."""

Factor = Term | Expression
"""A part of a `Product`, `Ratio` or `Sum`. An `Expression` here has at least two terms."""


def _term_key(term: Factor) -> tuple:
    # The leading number keeps keys of different kinds from being compared any further. Sums come
    # last, because written last in a product they need no parentheses.
    if isinstance(term, Query):
        atoms, evidence = (
            tuple(map(_formula_key, part)) for part in (term.atoms, term.evidence)
        )
        return (0, term.source or "", atoms, evidence)
    if isinstance(term, Ratio):
        return (1, _term_key(term.numerator), _term_key(term.denominator))
    if isinstance(
        term, Expression
    ):  # equality ignores the order of terms, so the key must too
        return (2, tuple(sorted((_term_key(t), w) for w, t in term.terms)))
    if isinstance(term, Product):
        return (3, tuple(map(_term_key, term.factors)))
    return (
        4,
        tuple((b.variable, b.value) for b in term.bindings),
        _term_key(term.body),
    )


_ONE = Product(())

# Arithmetic on expressions. Weights always end up in the outermost expression.


def _constant(value: float | Fraction) -> Expression:
    return Expression(((_weight(value), _ONE),))


def _split(value: _Linear) -> tuple[Fraction, Factor]:
    """Write a value as weight * factor. Zero has weight 0."""
    terms = value._terms()
    if len(terms) > 1:
        return Fraction(1), value
    return terms[0] if terms else (Fraction(0), _ONE)


def _multiply(values: Iterable[_Linear]) -> Expression:
    """Multiply from left to right. A constant times a sum of terms is distributed over it."""
    weight, factors = Fraction(1), []
    for value in values:
        w, factor = _split(value)
        if w == 0:
            return Expression(())
        if isinstance(factor, Expression) and not factors:
            factors, weight = [factor._scaled(weight)], Fraction(1)
        elif (
            factor == _ONE and len(factors) == 1 and isinstance(factors[0], Expression)
        ):
            factors = [factors[0]._scaled(w)]
        else:
            weight *= w
            if factor != _ONE:
                factors.append(factor)
    if len(factors) == 1:
        return factors[0]._scaled(weight)
    return Expression(((weight, Product(tuple(factors))),))


def _divide(value: _Linear, divisor: _Linear) -> Expression:
    (w, numerator), (v, denominator) = _split(value), _split(divisor)
    if v == 0:
        raise ZeroDivisionError("division by an expression equal to 0")
    if denominator == _ONE:
        return value._scaled(1 / v)
    return Expression(((w / v, Ratio(numerator, denominator)),))


def _sum(bindings: tuple[Assignment, ...], value: _Linear) -> Expression:
    weight, body = _split(value)
    return Expression(((weight, Sum(bindings, body)),))


Node = Query | Expression
"""Any top-level result of `ctfql.parse`."""
