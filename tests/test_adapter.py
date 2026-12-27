"""The Adapter contract: what is converted, what is rejected, and one that computes numbers."""

import operator
import pickle
from contextlib import contextmanager
from fractions import Fraction
from itertools import product
from math import prod

import pytest

from ctfql import (
    Adapter,
    Assignment,
    Category,
    Nested,
    PotentialOutcome,
    UnknownVariableError,
    UnsupportedError,
    parse,
    parse_expression,
)


class Minimal(Adapter):
    """Only what is required. It records the calls, to show that rejected queries make none."""

    def __init__(self):
        self.calls = 0

    def atom(self, atom):
        self.calls += 1
        return (atom.variable, atom.value)

    def query(self, event, evidence, source):
        return (event, evidence)


def test_a_minimal_adapter_converts_conjunctive_queries():
    assert Minimal().convert(parse("P(Y_{X=1}=1, Z=0 | X=0)")) == (
        [("Y", 1), ("Z", 0)],
        [("X", 0)],
    )


@pytest.mark.parametrize(
    "text, message",
    [
        ("P(Y=1 or X=1)", "'or': X=1 or Y=1"),
        ("P(not Y=1)", "'not': not Y=1"),
        ("P(Y=1 | not X=1)", "'not': not X=1"),
        ("P(Y=1 | X_{Z=1}=0)", "interventions in the evidence: X_{Z=1}=0"),
        ("P(Y=1 | do(X=1), Z=0)", "interventions in the evidence: Z_{X=1}=0"),
        ("P(Y_{M_{X=0}}=1)", "nested interventions: Y_{M_{X=0}}=1"),
        ("P(Y=y)", "symbolic values: Y=y"),
        ("P(Y_{X=x}=1)", "symbolic values: Y_{X=x}=1"),
        ("P_{trial}(Y=1)", "named distributions: P_{trial}(Y=1)"),
        ("P(Y=1) - P(Y=0)", "linear combinations: P(Y=1) - P(Y=0)"),
        ("0", "linear combinations: 0"),
    ],
)
def test_everything_else_is_rejected_by_default(text, message):
    adapter = Minimal()
    for method in (adapter.check, adapter.convert):
        with pytest.raises(UnsupportedError) as info:
            method(parse(text))
        assert str(info.value) == f"Minimal does not support {message}"
    assert adapter.calls == 0


@pytest.mark.parametrize(
    "text, message",
    [
        ("1 - P(Y=1)", "constants: 1"),
        ("P(Y=1) * P(X=1)", "products"),
        ("P(Y=1) / P(X=1)", "quotients"),
        ("sum_{M=m} P(M=m)", "sums over values"),
        ("P(Y=1) + P(X=1 or Y=1)", "'or'"),
    ],
)
def test_supporting_one_operation_does_not_enable_the_others(text, message):
    class Linear(Minimal):
        def linear_combination(self, terms):
            return terms

    with pytest.raises(UnsupportedError, match=message):
        Linear().convert(parse(text))


def test_a_single_term_needs_no_linear_combination():
    class Products(Minimal):
        def product(self, factors):
            return factors

    text = "P(X=1) * P(Y=1)"
    assert Products().convert(parse(text)) == [([("X", 1)], []), ([("Y", 1)], [])]
    assert Minimal().convert(parse_expression("P(Y=1)")) == ([("Y", 1)], [])
    for text, message in [("2 * P(X=1) * P(Y=1)", "linear"), ("P(X=1) / P(Y=1)", "quotients")]:
        with pytest.raises(UnsupportedError, match=message):
            Products().convert(parse(text))


def test_the_contract_is_enforced_when_the_class_is_defined():
    class Incomplete(Adapter):
        def atom(self, atom):
            return atom

    with pytest.raises(TypeError, match="query"):
        Incomplete()
    for wrong in ({"nestd"}, "nested"):
        with pytest.raises(TypeError, match="supports must be"):
            type("Typo", (Minimal,), {"supports": wrong})


def test_other_objects_and_pickling():
    with pytest.raises(TypeError, match="str"):
        Minimal().convert("P(Y=1)")
    error = pickle.loads(pickle.dumps(UnsupportedError("no")))
    assert isinstance(error, ValueError) and str(error) == "no"


# ---------------------------------------------------------------------------
# Matching the variables of a model
# ---------------------------------------------------------------------------


class ModelVariable:
    def __init__(self, name, domain):
        self.name, self.domain = name, domain


class Bound(Adapter):
    """Takes a model, here just a list of variables, and returns the model's own variables."""

    supports = {"nested", "symbols", "counterfactual_evidence"}

    def __init__(self, model):
        super().__init__({v.name: v for v in model})

    def check_value(self, variable, value):
        if isinstance(value, int) and value not in self.variables[variable].domain:
            raise ValueError(f"{variable} cannot be {value}")

    def atom(self, atom):
        return self.variables[atom.variable]

    def query(self, event, evidence, source):
        return [*event, *evidence]

    def sum(self, bindings, body):
        return self.convert(body)


MODEL = [ModelVariable("X", {0, 1}), ModelVariable("Y", {0, 1, 2}), ModelVariable("M", {0, 1})]


def test_atoms_get_the_variables_of_the_model():
    assert Bound(MODEL).convert(parse("P(Y_{M_{X=0}}=2 | X=x)")) == [MODEL[1], MODEL[0]]


@pytest.mark.parametrize(
    "text",
    [
        "P(W=1)",
        "P(Y=1 | W=1)",
        "P(Y_{W=1}=1)",
        "P(Y_{W_{X=0}}=1)",
        "P(Y_{M_{W=0}}=1)",
        "sum_{W=w} P(Y=1)",
    ],
)
def test_names_that_the_model_lacks_are_rejected(text):
    with pytest.raises(UnknownVariableError, match="no variable 'W' .it has 'M', 'X', 'Y'."):
        Bound(MODEL).convert(parse(text))


@pytest.mark.parametrize(
    "text", ["P(X=2)", "P(Y=1 | X=2)", "P(Y_{X=2}=1)", "P(Y_{M_{X=2}}=1)", "P(Y=1 | do(X=2))"]
)
def test_values_outside_the_domain_are_rejected(text):
    with pytest.raises(ValueError, match="X cannot be 2"):
        Bound(MODEL).check(parse(text))


def test_a_model_without_variables_rejects_every_name():
    with pytest.raises(UnknownVariableError, match="it has none"):
        Bound([]).check(parse("P(Y=1)"))


# ---------------------------------------------------------------------------
# An adapter that supports everything and computes exact probabilities
# ---------------------------------------------------------------------------


class Evaluator(Adapter):
    """Events become functions of the noise, and probabilities become numbers.

    U is a hidden cause of X and Y, and X affects Y only through M. Each source has its own U.
    """

    supports = {"categories", "counterfactual_evidence", "nested", "sources", "symbols"}
    categories = {"no": 0, "yes": 1}
    operators = {
        "=": operator.eq,
        "<": operator.lt,
        "<=": operator.le,
        ">": operator.gt,
        ">=": operator.ge,
    }
    sources = {None: Fraction(1, 3), "trial": Fraction(1, 2)}
    noise = {"Ux": Fraction(1, 4), "Um": Fraction(1, 5), "Uy": Fraction(2, 5)}
    model = {
        "X": lambda v, u: u["U"] ^ u["Ux"],
        "M": lambda v, u: v["X"] ^ u["Um"],
        "Y": lambda v, u: (v["M"] & u["Uy"]) | u["U"],
    }

    def __init__(self, free=None, **symbols):
        self.free = free or {}  # the value at which to evaluate each free variable
        self.symbols = symbols

    def number(self, value):
        if isinstance(value, Category):
            return self.categories[value.name]
        return self.symbols[value] if isinstance(value, str) else value

    def solve(self, u, subscript):
        forced = {
            i.variable: self.solve(u, i.subscript)[i.variable]
            if isinstance(i, Nested)
            else self.number(i.value)
            for i in subscript
        }
        v = {}
        for name, equation in self.model.items():
            v[name] = forced[name] if name in forced else equation(v, u)
        return v

    def atom(self, atom):
        return lambda u: self.solve(u, atom.subscript)[atom.variable] == self.number(atom.value)

    def free_variable(self, outcome):
        name = outcome.variable
        return lambda u: self.solve(u, outcome.interventions)[name] == self.free[name]

    def comparison(self, comparison):
        left, right = comparison.left, comparison.right
        compare = self.operators[comparison.operator]

        def holds(u):
            if isinstance(right, PotentialOutcome):
                other = self.solve(u, right.interventions)[right.variable]
            else:
                other = self.number(right)
            return compare(self.solve(u, left.interventions)[left.variable], other)

        return holds

    def conjunction(self, parts):
        return lambda u: all(part(u) for part in parts)

    def disjunction(self, parts):
        return lambda u: any(part(u) for part in parts)

    def negation(self, part):
        return lambda u: not part(u)

    def query(self, event, evidence, source):
        noise = {"U": self.sources[source], **self.noise}
        joint = total = Fraction(0)
        for values in product([0, 1], repeat=len(noise)):
            u = dict(zip(noise, values, strict=True))
            weight = prod(p if u[name] else 1 - p for name, p in noise.items())
            if all(e(u) for e in evidence):
                total += weight
                joint += weight * all(e(u) for e in event)
        return joint / total

    def linear_combination(self, terms):
        return sum((w * value for w, value in terms), Fraction(0))

    def product(self, factors):
        return prod(factors, start=Fraction(1))

    def ratio(self, numerator, denominator):
        return numerator / denominator

    @contextmanager
    def binding(self, symbols):
        outer, self.symbols = self.symbols, self.symbols | symbols
        yield
        self.symbols = outer

    def sum(self, bindings, body):
        names = [b.value for b in bindings]
        total = Fraction(0)
        for values in product([0, 1], repeat=len(names)):
            with self.binding(dict(zip(names, values, strict=True))):
                total += self.convert(body)
        return total


@pytest.mark.parametrize(
    "left, right",
    [
        # The front-door formula identifies the effect of X on Y.
        (
            "P(Y=y | do(X=x))",
            "sum_{M=m} P(M=m | X=x) * sum_{X=x'} P(Y=y | M=m, X=x') * P(X=x')",
        ),
        ("P(Y=y | X=x)", "P(Y=y, X=x) / P(X=x)"),
        ("P(Y=1 or X=1)", "P(Y=1) + P(X=1) - P(Y=1, X=1)"),
        ("P(not (Y=1 and X=1))", "1 - P(Y=1, X=1)"),
        ("P(Y_{X=1}=1 | Y_{X=0}=0)", "P(Y_{X=1}=1, Y_{X=0}=0) / P(Y_{X=0}=0)"),
        ("P(Y_{X=1, M_{X=0}}=1)", "P(Y_{X=0}=1)"),  # X acts only through M
        ("sum_{M=x} P(M=x)", "1"),  # the inner x hides the outer one
        ("0", "P(Y=1) - P(Y=1)"),
    ],
)
def test_evaluator_confirms_known_identities(left, right):
    for x, y in product([0, 1], repeat=2):
        adapter = Evaluator(x=x, y=y)
        assert adapter.convert(parse(left)) == adapter.convert(parse_expression(right))
        assert adapter.symbols == {"x": x, "y": y}


def test_evaluator_uses_the_source():
    adapter = Evaluator()
    assert adapter.convert(parse("P_{trial}(Y=1)")) != adapter.convert(parse("P(Y=1)"))
    assert parse("sum_{M=m} P(M=m)").terms[0][1].bindings == (Assignment("M", "m"),)
