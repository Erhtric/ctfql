"""The contract between ctfql and a library that uses its queries.

An `Adapter` turns syntax-tree nodes into the objects, or the numbers, of another library.

It walks the tree and calls one method for each kind of node. Two methods are required::

    >>> import ctfql
    >>> class ToWords(ctfql.Adapter):
    ...     def atom(self, atom):
    ...         return f"{atom.variable} is {atom.value}"
    ...
    ...     def query(self, event, evidence, source):
    ...         text = "chance that " + " and ".join(event)
    ...         return text + (" given " + " and ".join(evidence) if evidence else "")
    >>> ToWords().convert(ctfql.parse("P(Y=1 | X=0)"))
    'chance that Y is 1 given X is 0'

Everything else is optional, and rejected unless the adapter says that it handles it::

    >>> ToWords().convert(ctfql.parse("P(Y=1 or Z=1)"))
    Traceback (most recent call last):
    ctfql.errors.UnsupportedError: ToWords does not support 'or': Y=1 or Z=1

A query names its variables, and says nothing about the model they live in. An adapter brings
the two together: give it the variables of a model, and other names are rejected::

    >>> adapter = ToWords({"X": "treatment", "Y": "outcome"})
    >>> adapter.convert(ctfql.parse("P(W=1)"))
    Traceback (most recent call last):
    ctfql.errors.UnknownVariableError: The model has no variable 'W' (it has 'X', 'Y')

So a query that an adapter was not written for fails with a clear message instead of being misread,
also when a later version of ctfql adds something new to the language.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping, Sequence
from fractions import Fraction
from typing import Any, ClassVar, Generic, TypeVar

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
    Or,
    PotentialOutcome,
    Product,
    Query,
    Ratio,
    Sum,
    Value,
)
from .errors import UnknownVariableError, UnsupportedError
from .formatter import _entry, _expression, _term

__all__ = ["Adapter"]

EventT = TypeVar("EventT")
"""What the consuming library uses for an event such as Y_{X=1}=1."""

ResultT = TypeVar("ResultT")
"""What it uses for a probability, or a formula made of probabilities."""

# Features that reach an adapter inside the arguments of `atom` and `query`, where they are easy to
# overlook. The other features have a method of their own.
_DETAILS = {
    "categories": "categories",
    "counterfactual_evidence": "interventions in the evidence",
    "nested": "nested interventions",
    "sources": "named distributions",
    "symbols": "symbolic values",
}


class Adapter(ABC, Generic[EventT, ResultT]):
    """Base class for converting ctfql nodes into the objects of another library.

    Implement `atom` and `query`, and override the other methods for the operations you support.

    `supports` declares the features that show up *inside* an atom or a query, where code that does
    not expect them could ignore them by mistake:

    - "categories": values may be a `Category` (`S="low"`) instead of an integer.
    - "counterfactual_evidence": atoms of the evidence may have a subscript (`Y_{X=0}=0`). This also
      covers evidence next to do(...), as in `P(Y=1 | do(X=1), Z=0)`.
    - "nested": a subscript may hold `Nested` interventions (`Y_{M_{X=0}}`).
    - "sources": `source` may be a name (`P_{trial}(...)`) instead of None.
    - "symbols": values may be strings (`X=x`) instead of integers. Needed for sums.

    `variables` connects a query to a model, such as a structural causal model. It maps each name
    that a query may use to the model's own variable, of any type. An adapter usually takes the
    model and builds the mapping from it::

        def __init__(self, scm):
            super().__init__({v.name: v for v in scm.endogenous_variables})

    Then `self.variables[atom.variable]` is the model's variable, and queries that name any other
    are rejected. Override `check_value` to check values against the variable's domain as well.
    Without `variables`, names are not checked.
    """

    supports: ClassVar[Iterable[str]] = ()
    variables: Mapping[str, Any] | None = None

    def __init__(self, variables: Mapping[str, Any] | None = None) -> None:
        self.variables = variables

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if isinstance(cls.supports, str) or not set(cls.supports) <= set(_DETAILS):
            raise TypeError(
                f"{cls.__name__}.supports must be a collection of names among {sorted(_DETAILS)}, "
                f"got {cls.supports!r}"
            )

    # -- required ------------------------------------------------------------

    @abstractmethod
    def atom(self, atom: Atom) -> EventT:
        """Convert `Y_{subscript}=value`."""

    @abstractmethod
    def query(
        self, event: Sequence[EventT], evidence: Sequence[EventT], source: str | None
    ) -> ResultT:
        """Convert `P(event, ... | evidence, ...)`. The entries of each list are joined by "and"."""

    # -- optional: matching the model ----------------------------------------

    def check_value(self, variable: str, value: Value) -> None:
        """Raise `ValueError` if the variable cannot take this value. By default, all are accepted.

        Called for every value in a query, those of interventions included. With "symbols" in
        `supports`, a value may be a symbol, which has no number yet. The value of a comparison such
        as `Y>=2` is checked too.
        """

    # -- optional: logical expressions ---------------------------------------

    def conjunction(self, parts: Sequence[EventT]) -> EventT:
        """Convert an "and" found inside "or" or "not"."""
        raise NotImplementedError

    def disjunction(self, parts: Sequence[EventT]) -> EventT:
        """Convert "or"."""
        raise NotImplementedError

    def negation(self, part: EventT) -> EventT:
        """Convert "not"."""
        raise NotImplementedError

    # -- optional: free variables --------------------------------------------

    def free_variable(self, outcome: PotentialOutcome) -> EventT:
        """Convert a variable without a value, such as Y and X in `P(Y | X)`.

        The query is then a whole distribution, with one probability for each value of Y and X.
        """
        raise NotImplementedError

    # -- optional: comparisons -----------------------------------------------

    def comparison(self, comparison: Comparison) -> EventT:
        """Convert `Y>=2` or `Y_{X=0}<Y_{X=1}`.

        `comparison.right` is a value or a `PotentialOutcome`. Whether the values of the variables
        have an order, and which one, is up to the model: raise `ValueError` if they do not.

        "Y!=0" does not come here: it is the `negation` of an atom.
        """
        raise NotImplementedError

    # -- optional: expressions -----------------------------------------------

    def linear_combination(self, terms: Sequence[tuple[Fraction, ResultT]]) -> ResultT:
        """Convert a weighted sum. An empty list is the constant 0.

        Without this method, an expression that is a single term of weight 1 is still accepted, and
        converted as that term.
        """
        raise NotImplementedError

    def product(self, factors: Sequence[ResultT]) -> ResultT:
        """Convert a product. An empty list is the constant 1."""
        raise NotImplementedError

    def ratio(self, numerator: ResultT, denominator: ResultT) -> ResultT:
        """Convert a quotient."""
        raise NotImplementedError

    def sum(self, bindings: Sequence[Assignment], body: Factor) -> ResultT:
        """Convert a sum over the values of variables, `sum_{M=m} body`.

        Unlike the other methods, this one receives the body before conversion, because an adapter
        that computes numbers has to convert it once for each value. Call `self.convert(body)`.
        """
        raise NotImplementedError

    # -- provided ------------------------------------------------------------

    def convert(self, node: Factor) -> ResultT:
        """Convert a query, an expression or a part of one, after checking all of it.

        Raises:
            UnsupportedError: If the node uses a feature that the adapter does not support.
            UnknownVariableError: If it names a variable that is not in `variables`.
            ValueError: If `check_value` rejects a value.
            TypeError: If `node` is not a query or an expression.
        """
        self.check(node)
        return self._convert(node)

    def check(self, node: Factor) -> None:
        """Raise the errors listed in `convert`, without converting anything."""
        if isinstance(node, Query):
            if node.source is not None:
                self._need_detail("sources", node)
            for formula in node.atoms:
                self._check_formula(formula, evidence=False)
            for formula in node.evidence:
                self._check_formula(formula, evidence=True)
        elif isinstance(node, Expression):
            if not self._is_single_term(node):
                self._need_method("linear_combination", "linear combinations", node)
            for _, term in node.terms:
                self.check(term)
        elif isinstance(node, Product):
            self._need_method("product", "products" if node.factors else "constants", node)
            for factor in node.factors:
                self.check(factor)
        elif isinstance(node, Ratio):
            self._need_method("ratio", "quotients", node)
            self.check(node.numerator)
            self.check(node.denominator)
        elif isinstance(node, Sum):
            self._need_method("sum", "sums over values", node)
            for binding in node.bindings:
                self._check_variable(binding.variable)
            self.check(node.body)
        else:
            raise TypeError(f"Cannot convert object of type {type(node).__name__}")

    def _check_formula(self, formula: Formula | PotentialOutcome, evidence: bool) -> None:
        if isinstance(formula, Atom):
            values = [(formula.variable, formula.value)]
            self._check_event(formula, values, formula.subscript, evidence)
        elif isinstance(formula, PotentialOutcome):
            self._need_method("free_variable", "variables without a value", formula)
            self._check_variable(formula.variable)
            self._check_event(formula, [], formula.interventions, evidence)
        elif isinstance(formula, Comparison):
            self._need_method("comparison", "comparisons", formula)
            left, right = formula.left, formula.right
            self._check_variable(left.variable)
            if isinstance(right, PotentialOutcome):
                self._check_variable(right.variable)
                subscripts = left.interventions + right.interventions
                self._check_event(formula, [], subscripts, evidence)
            else:
                values = [(left.variable, right)]
                self._check_event(formula, values, left.interventions, evidence)
        elif isinstance(formula, Not):
            self._need_method("negation", "'not'", formula)
            self._check_formula(formula.operand, evidence)
        else:
            name, word = (
                ("disjunction", "or") if isinstance(formula, Or) else ("conjunction", "and")
            )
            self._need_method(name, f"'{word}'", formula)
            for operand in formula.operands:
                self._check_formula(operand, evidence)

    def _check_event(
        self,
        event: Atom | Comparison | PotentialOutcome,
        values: list[tuple[str, Value]],
        interventions: tuple[Intervention, ...],
        evidence: bool,
    ) -> None:
        """Check the interventions of an atom or comparison, and `values` with theirs."""
        if evidence and interventions:
            self._need_detail("counterfactual_evidence", event)
        for item in interventions:
            if isinstance(item, Nested):
                self._need_detail("nested", event)
                self._check_variable(item.variable)
                values += [(a.variable, a.value) for a in item.subscript]
            else:
                values.append((item.variable, item.value))
        if any(isinstance(value, str) for _, value in values):
            self._need_detail("symbols", event)
        if any(isinstance(value, Category) for _, value in values):
            self._need_detail("categories", event)
        for variable, value in values:
            self._check_variable(variable)
            self.check_value(variable, value)

    def _check_variable(self, name: str) -> None:
        if self.variables is not None and name not in self.variables:
            known = ", ".join(repr(v) for v in sorted(self.variables)) or "none"
            raise UnknownVariableError(f"The model has no variable {name!r} (it has {known})")

    def _defines(self, method: str) -> bool:
        return getattr(type(self), method) is not getattr(Adapter, method)

    @staticmethod
    def _is_single_term(expression: Expression) -> bool:
        return len(expression.terms) == 1 and expression.terms[0][0] == 1

    def _need_method(
        self, method: str, feature: str, node: Factor | Formula | PotentialOutcome
    ) -> None:
        if not self._defines(method):
            self._reject(feature, node)

    def _need_detail(self, name: str, node: Factor | Formula | PotentialOutcome) -> None:
        if name not in self.supports:
            self._reject(_DETAILS[name], node)

    def _reject(self, feature: str, node: Factor | Formula | PotentialOutcome) -> None:
        if isinstance(node, (Formula, PotentialOutcome)):
            text = _entry(node)
        else:
            text = _expression(node) if isinstance(node, Expression) else _term(node)
        raise UnsupportedError(f"{type(self).__name__} does not support {feature}: {text}")

    def _convert(self, node: Factor) -> ResultT:
        if isinstance(node, Query):
            event = [self._convert_formula(f) for f in node.atoms]
            return self.query(event, [self._convert_formula(f) for f in node.evidence], node.source)
        if isinstance(node, Expression):
            if not self._defines("linear_combination"):
                return self._convert(node.terms[0][1])
            return self.linear_combination([(w, self._convert(term)) for w, term in node.terms])
        if isinstance(node, Product):
            return self.product([self._convert(f) for f in node.factors])
        if isinstance(node, Ratio):
            return self.ratio(self._convert(node.numerator), self._convert(node.denominator))
        return self.sum(node.bindings, node.body)

    def _convert_formula(self, formula: Formula | PotentialOutcome) -> EventT:
        if isinstance(formula, PotentialOutcome):
            return self.free_variable(formula)
        if isinstance(formula, Atom):
            return self.atom(formula)
        if isinstance(formula, Comparison):
            return self.comparison(formula)
        if isinstance(formula, Not):
            return self.negation(self._convert_formula(formula.operand))
        parts = [self._convert_formula(f) for f in formula.operands]
        return self.conjunction(parts) if isinstance(formula, And) else self.disjunction(parts)
