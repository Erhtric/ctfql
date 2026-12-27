"""Variables without a value: P(Y | X) is a whole distribution."""

import re
from itertools import product

import pytest
from test_adapter import Evaluator, Minimal

from ctfql import (
    Atom,
    P,
    PotentialOutcome,
    Query,
    QuerySyntaxError,
    UnknownVariableError,
    UnsupportedError,
    format,
    parse,
    tree,
    variables,
)

X, Y, M = variables("X", "Y", "M")


@pytest.mark.parametrize(
    "text, query, written",
    [
        ("P(Y)", P(Y), "P(Y)"),
        ("P(Y, X)", P(X, Y), "P(X, Y)"),
        ("P(Y | X, M=1)", P(Y, given=[X, M.equals(1)]), "P(Y | M=1, X)"),
        ("P(Y_{X=1} | M)", P(Y.subscript(X.equals(1)), given=M), "P(Y_{X=1} | M)"),
        ("P(Y_{})", P(Y), "P(Y)"),
        ("P(Y | do(X=x), M)", parse("P(Y_{X=x} | M_{X=x})"), "P(Y_{X=x} | M_{X=x})"),
        ("P(Y, X=1 or M=1)", P(Y, X.equals(1) | M.equals(1)), "P(Y, M=1 or X=1)"),
        ("P(do, or | and)", P(*variables("do", "or"), given=variables("and")), "P(do, or | and)"),
        ("P(`not`)", P(*variables("not")), "P(`not`)"),
        ("P(Y | `not`)", P(Y, given=variables("not")), "P(Y | `not`)"),
    ],
)
def test_text_objects_and_format_agree(text, query, written):
    assert parse(text) == query
    assert format(query) == written
    assert parse(written) == query


def test_a_free_variable_is_not_a_value():
    assert parse("P(Y | X)") == Query((PotentialOutcome("Y"),), (PotentialOutcome("X"),))
    assert parse("P(Y)") != parse("P(Y=y)") == Query((Atom("Y", "y"),))
    assert tree(parse("P(Y_{X=1} | M)")).splitlines() == [
        "Query",
        "├── atoms",
        "│   └── PotentialOutcome Y",
        "│       └── Assignment X=1",
        "└── evidence",
        "    └── PotentialOutcome M",
    ]


@pytest.mark.parametrize(
    "text, position, message",
    [
        ("P(Y", 3, "Expected '='"),
        ("P((Y))", 4, "Expected '='"),
        ("P(Y or X=1)", 4, "Expected '='"),
        ("P(not Y)", 7, "Expected '='"),
        ("P(X=1 and Y)", 11, "Expected '='"),
        ("P(Y')", 2, "Primes are only allowed"),
        ("P(Y | do(X))", 10, "Expected '='"),
        ("P(Y | X, X)", 9, "given twice"),
        ("P(Y | X, X=1)", 9, "given twice"),
        ("P(Y | X_{}, X=1)", 12, "given twice"),
        ("P(Y_{} | do(X=1))", 2, "cannot be combined with subscripts"),
        ("sum_{M} P(M)", 6, "Expected '='"),
    ],
)
def test_syntax_errors(text, position, message):
    with pytest.raises(QuerySyntaxError, match=re.escape(message)) as info:
        parse(text)
    assert info.value.position == position


def test_invalid_nodes():
    with pytest.raises(ValueError, match="more than once"):
        P(Y, given=[X, X.equals(1)])
    with pytest.raises(TypeError):
        X.equals(1) | Y


def test_adapters():
    class Free(Minimal):
        def free_variable(self, outcome):
            return (outcome.variable, None)

    with pytest.raises(UnsupportedError, match="Minimal does not support variables without a val"):
        Minimal().check(parse("P(Y=1 | X)"))
    assert Free().convert(parse("P(Y=1 | X)")) == ([("Y", 1)], [("X", None)])
    with pytest.raises(UnsupportedError, match="interventions in the evidence: M_{X=1}"):
        Free().check(parse("P(Y=1 | M_{X=1})"))
    adapter = Free()
    adapter.variables = {"Y": 0}
    for text in ("P(X)", "P(Y_{X=1})"):
        with pytest.raises(UnknownVariableError, match="'X'"):
            adapter.check(parse(text))


def test_the_front_door_formula_as_a_distribution():
    formula = parse("sum_{M=m} P(M=m | X) * sum_{X=x} P(X=x) * P(Y | M=m, X=x)")
    for x, y in product([0, 1], repeat=2):
        effect = Evaluator(x=x, y=y).convert(parse("P(Y=y | do(X=x))"))
        assert Evaluator(free={"X": x, "Y": y}).convert(formula) == effect
