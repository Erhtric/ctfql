"""Parsing, formatting and error reporting."""

import re

import pytest

from ctfql import (
    Assignment,
    Atom,
    Expression,
    Monotonicity,
    Potential,
    Query,
    QuerySyntaxError,
    format,
    parse,
    parse_expression,
    parse_monotonicity,
    parse_query,
)


def sub(**assignments):
    return tuple(Assignment(k, v) for k, v in assignments.items())


PNS = Query((Atom("Y", 1, sub(X=1)), Atom("Y", 0, sub(X=0))))
Y1 = Query((Atom("Y", 1, sub(X=1)),))
Y0 = Query((Atom("Y", 1, sub(X=0)),))

# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("P(Y=1)", Query((Atom("Y", 1),))),
        ("P(Y_{X=1}=1, Y_{X=0}=0)", PNS),
        ("  P ( Y_{ X = 1 } = 1 ,Y_{X=0}=0 )  ", PNS),
        ("P(Y_{X=1}=1 | X=0, Y=0)", Query((Atom("Y", 1, sub(X=1)),), (Atom("X", 0), Atom("Y", 0)))),
        ("P(Y_{X=1, Z=2}=3)", Query((Atom("Y", 3, sub(X=1, Z=2)),))),
        (
            "P(Y_{X=0, M_{X=1}}=1)",
            Query((Atom("Y", 1, (Assignment("X", 0), Assignment("M", Potential("M", sub(X=1))))),)),
        ),
        ("P(`my_var`_{X1=1}=0)", Query((Atom("my_var", 0, sub(X1=1)),))),
        ("P(P_{X=1}=1)", Query((Atom("P", 1, sub(X=1)),))),
    ],
)
def test_parse_query(text, expected):
    assert parse_query(text) == expected
    assert parse(text) == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("P(Y_{X=1}=1) - P(Y_{X=0}=1)", ((1.0, Y1), (-1.0, Y0))),
        ("0.5 * P(Y_{X=1}=1) + 0.5 * P(Y_{X=0}=1)", ((0.5, Y1), (0.5, Y0))),
        ("-2P(Y_{X=1}=1)", ((-2.0, Y1),)),
        ("+P(Y_{X=1}=1) + 1e-1 * P(Y_{X=0}=1)", ((1.0, Y1), (0.1, Y0))),
        ("P(Y_{X=1}=1) + P(Y_{X=1}=1)", ((2.0, Y1),)),
        ("P(Y_{X=1}=1) - P(Y_{X=1}=1) + P(Y_{X=0}=1)", ((1.0, Y0),)),
    ],
)
def test_parse_expression(text, expected):
    assert parse_expression(text).terms == expected


def test_parse_returns_most_specific_type():
    assert isinstance(parse("P(Y=1)"), Query)
    assert isinstance(parse("1 * P(Y=1)"), Query)
    assert isinstance(parse("2 * P(Y=1)"), Expression)
    assert isinstance(parse("P(Y=1) - P(Y=0)"), Expression)
    assert isinstance(parse("Y_{X=1} >= Y_{X=0}"), Monotonicity)


@pytest.mark.parametrize("text", ["Y_{X=1} >= Y_{X=0}", "Y_{X=0} <= Y_{X=1}"])
def test_parse_monotonicity(text):
    assert parse_monotonicity(text) == Monotonicity("Y", upper=sub(X=1), lower=sub(X=0))


# ---------------------------------------------------------------------------
# Round trip
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "node",
    [
        PNS,
        Query((Atom("Y", 1, sub(X=1)),), (Atom("X", 0), Atom("Y", 0))),
        Query((Atom("Y", 1, (Assignment("X", 0), Assignment("M", Potential("M", sub(X=1))))),)),
        Query((Atom("my_var", 2, sub(X=1)),), (Atom("other var", 1),)),
        Expression(((1.0, PNS), (-0.25, Y1))),
        Expression(((-1.0, PNS),)),
        Expression(((0.1, PNS), (3.0, Y0))),
        Monotonicity("Y", upper=sub(X=1, Z=1), lower=sub(X=0, Z=1)),
    ],
)
def test_round_trip(node):
    assert parse(format(node)) == node


def test_format_matches_notation():
    assert format(PNS) == "P(Y_{X=1}=1, Y_{X=0}=0)"
    assert format(Expression(((1.0, PNS), (-0.5, Y1)))) == (
        "P(Y_{X=1}=1, Y_{X=0}=0) - 0.5 * P(Y_{X=1}=1)"
    )
    assert format(Monotonicity("Y", upper=sub(X=1), lower=sub(X=0))) == "Y_{X=1} >= Y_{X=0}"
    assert format(Query((Atom("Y", 1, (Assignment("M", Potential("M", sub(X=1))),)),))) == (
        "P(Y_{M_{X=1}}=1)"
    )


def test_format_rejects_empty_expression_and_other_objects():
    with pytest.raises(ValueError, match="empty"):
        format(Expression(()))
    with pytest.raises(TypeError):
        format("P(Y=1)")


# ---------------------------------------------------------------------------
# Errors point at the offending position
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, position, message",
    [
        ("P(Y_{X=1}=1", 11, "Expected ')'"),
        ("P(Y_{X=1}=-1)", 10, "non-negative integer"),
        ("P(Y_{X=1}=1.5)", 10, "non-negative integer"),
        ("P(Y_{X=1, X=0}=1)", 10, "given twice"),
        ("P(Y=1 | X=0, X=1)", 13, "given twice"),
        ("Q(Y=1)", 0, "Expected a query"),
        ("P(Y=1) P(Y=0)", 7, "Unexpected"),
        ("P(Y=1) $", 7, "Unexpected character"),
        ("P()", 2, "variable name"),
        ("P(Y=1 | X=0) - P(Y=1 | X=1)", 15, "same evidence"),
        ("Y_{X=1} >= Z_{X=0}", 11, "same variable"),
        ("Y_{X=1} >= Y_{X=1}", 0, "same interventions"),
        ("Y_{M_{X=1}} >= Y_{M=0}", 4, "cannot use nested"),
        ("P(Y_{W_{V_{U=0}}}=1)", 9, "one level of nested"),
    ],
)
def test_syntax_errors(text, position, message):
    with pytest.raises(QuerySyntaxError, match=re.escape(message)) as info:
        parse(text)
    assert info.value.position == position
    assert info.value.text == text


def test_syntax_error_is_a_value_error_with_pointer():
    with pytest.raises(ValueError) as info:
        parse("P(Y_{X=1}=1")
    lines = str(info.value).splitlines()
    assert lines[-2].strip() == "P(Y_{X=1}=1"
    assert lines[-1].index("^") - 2 == 11


def test_parse_query_rejects_expressions():
    with pytest.raises(QuerySyntaxError, match="parse_expression"):
        parse_query("P(Y=1) - P(Y=0)")
