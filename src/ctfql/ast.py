"""The neutral syntax tree produced by the parser.

The nodes are frozen dataclasses that hold only strings, integers, floats and tuples. That makes
them hashable, ordered and free of any library's object model. An adapter in each consuming
library converts them into its own objects.

    Y_{X=0, M_{X=1}}=1      Atom("Y", 1, (
                                Assignment("X", 0),
                                Assignment("M", Potential("M", (Assignment("X", 1),))),
                            ))
    P(Y=1 | X=0)            Query((Atom("Y", 1),), evidence=(Atom("X", 0),))
    P(..) - 0.5 * P(..)     Expression(((1.0, q1), (-0.5, q2)))
    Y_{X=1} >= Y_{X=0}      Monotonicity("Y", upper=(Assignment("X", 1),),
                                          lower=(Assignment("X", 0),))

Every node validates itself on construction and raises `ValueError` if it is malformed.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["Assignment", "Potential", "Atom", "Query", "Expression", "Monotonicity", "Node"]


def _check_name(name: object, what: str) -> None:
    if not isinstance(name, str) or not name or "`" in name:
        raise ValueError(f"{what} must be a non-empty string without backticks, got {name!r}")


def _check_value(value: object, what: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{what} must be a non-negative integer, got {value!r}")


def _check_subscript(subscript: tuple[Assignment, ...], what: str) -> None:
    if not isinstance(subscript, tuple) or not all(isinstance(a, Assignment) for a in subscript):
        raise ValueError(f"{what} must be a tuple of Assignment")
    names = [a.variable for a in subscript]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise ValueError(f"{what} intervenes on {duplicates} more than once")


def _is_flat(subscript: tuple[Assignment, ...]) -> bool:
    return all(not isinstance(a.value, Potential) for a in subscript)


@dataclass(frozen=True, slots=True)
class Potential:
    """A counterfactual variable used as an intervention value, e.g. `M_{X=1}` in `Y_{M_{X=1}}`.

    Its subscript must be flat (no further nesting).
    """

    variable: str
    subscript: tuple[Assignment, ...]

    def __post_init__(self) -> None:
        _check_name(self.variable, "Variable name")
        _check_subscript(self.subscript, f"Subscript of {self.variable}")
        if not self.subscript:
            raise ValueError(f"Nested variable {self.variable} needs a non-empty subscript")
        if not _is_flat(self.subscript):
            raise ValueError("Only one level of nested interventions is supported")


@dataclass(frozen=True, slots=True)
class Assignment:
    """One entry of a subscript: `X=1`, or `M=M_{X=1}` for a nested intervention."""

    variable: str
    value: int | Potential

    def __post_init__(self) -> None:
        _check_name(self.variable, "Variable name")
        if isinstance(self.value, Potential):
            if self.value.variable != self.variable:
                raise ValueError(
                    f"A nested intervention on {self.variable} must use a potential of "
                    f"{self.variable}, got {self.value.variable}"
                )
        else:
            _check_value(self.value, f"Intervention value of {self.variable}")


@dataclass(frozen=True, slots=True)
class Atom:
    """An atomic proposition `Y_{subscript}=value`; with an empty subscript, `Y=value`."""

    variable: str
    value: int
    subscript: tuple[Assignment, ...] = ()

    def __post_init__(self) -> None:
        _check_name(self.variable, "Variable name")
        _check_value(self.value, f"Value of {self.variable}")
        _check_subscript(self.subscript, f"Subscript of {self.variable}")


@dataclass(frozen=True, slots=True)
class Query:
    """A conjunction of atoms with optional evidence: `P(atom, ... | X=0, ...)`."""

    atoms: tuple[Atom, ...]
    evidence: tuple[Atom, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.atoms, tuple) or not self.atoms:
            raise ValueError("A query needs at least one atom")
        if not all(isinstance(a, Atom) for a in self.atoms + self.evidence):
            raise ValueError("Query atoms and evidence must be Atom instances")
        if any(e.subscript for e in self.evidence):
            raise ValueError("Evidence atoms cannot have interventions")
        names = [e.variable for e in self.evidence]
        duplicates = sorted({n for n in names if names.count(n) > 1})
        if duplicates:
            raise ValueError(f"Evidence on {duplicates} given more than once")

    @property
    def evidence_key(self) -> frozenset[tuple[str, int]]:
        """The evidence as an order-independent set of (variable, value) pairs."""
        return frozenset((e.variable, e.value) for e in self.evidence)


@dataclass(frozen=True, slots=True)
class Expression:
    """A linear combination of queries: `w_1 * P(...) + w_2 * P(...) + ...`.

    Weights of repeated queries are added and zero weights are dropped, so `terms` lists each
    query at most once, in order of first appearance. All queries must share the same evidence,
    so a conditional expression has a single denominator.
    """

    terms: tuple[tuple[float, Query], ...]

    def __post_init__(self) -> None:
        merged: dict[Query, float] = {}
        for term in self.terms:
            if (
                not isinstance(term, tuple)
                or len(term) != 2
                or isinstance(term[0], bool)
                or not isinstance(term[0], (int, float))
                or not isinstance(term[1], Query)
            ):
                raise ValueError(f"Each term must be a (weight, Query) pair, got {term!r}")
            weight, query = term
            merged[query] = merged.get(query, 0.0) + float(weight)
        object.__setattr__(
            self, "terms", tuple((w, q) for q, w in merged.items() if w != 0.0)
        )
        evidence = {q.evidence_key for _, q in self.terms}
        if len(evidence) > 1:
            raise ValueError(
                "All queries in an expression must have the same evidence, found "
                + " and ".join(sorted(str(sorted(e)) for e in evidence))
            )


@dataclass(frozen=True, slots=True)
class Monotonicity:
    """The constraint `variable_{upper} >= variable_{lower}` for every unit."""

    variable: str
    upper: tuple[Assignment, ...]
    lower: tuple[Assignment, ...]

    def __post_init__(self) -> None:
        _check_name(self.variable, "Variable name")
        for side, subscript in (("upper", self.upper), ("lower", self.lower)):
            _check_subscript(subscript, f"The {side} subscript")
            if not subscript:
                raise ValueError(f"The {side} subscript cannot be empty")
            if not _is_flat(subscript):
                raise ValueError("Monotonicity constraints cannot use nested interventions")
        if set(self.upper) == set(self.lower):
            raise ValueError("Both sides have the same interventions")


Node = Query | Expression | Monotonicity
"""Any top-level result of `ctfql.parse`."""
