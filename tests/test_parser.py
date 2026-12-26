"""Parsing, formatting and error reporting."""

import re
from fractions import Fraction

import pytest

from ctfql import (
    Assignment,
    Atom,
    Expression,
    Nested,
    Query,
    QuerySyntaxError,
    format,
    parse,
    parse_expression,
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
            Query((Atom("Y", 1, (Assignment("X", 0), Nested("M", sub(X=1)))),)),
        ),
        ("P(`my_var`_{X1=1}=0)", Query((Atom("my_var", 0, sub(X1=1)),))),
        ("P(Y_{X=0}=0, Y_{X=1}=1)", PNS),
        (
            "P(Y_{X=x}=y, Y_{X=x'}=y')",
            Query((Atom("Y", "y", sub(X="x")), Atom("Y", "y'", sub(X="x'")))),
        ),
        ("P(Y=`y 1`)", Query((Atom("Y", "y 1"),))),
        ("P(`X'`=1)", Query((Atom("X'", 1),))),
        (
            "P(Y_{X=1}=1 | Y_{X=0}=0, X=0)",
            Query((Atom("Y", 1, sub(X=1)),), (Atom("X", 0), Atom("Y", 0, sub(X=0)))),
        ),
        (
            "P(Y_{X=1}=1 | Y_{X=0}=0, Y=0)",
            Query((Atom("Y", 1, sub(X=1)),), (Atom("Y", 0), Atom("Y", 0, sub(X=0)))),
        ),
        ("P(P_{X=1}=1)", Query((Atom("P", 1, sub(X=1)),))),
        ("P(Y=1 | do(X=1))", Y1),
        # do applies to the evidence too.
        ("P(Y=1 | do(X=1), Z=0)", Query((Atom("Y", 1, sub(X=1)),), (Atom("Z", 0, sub(X=1)),))),
        ("P(Y=1 | Z=0, do(X=1))", Query((Atom("Y", 1, sub(X=1)),), (Atom("Z", 0, sub(X=1)),))),
        (
            "P(Y=1, W=0 | do(X=1, Z=x))",
            Query((Atom("Y", 1, sub(X=1, Z="x")), Atom("W", 0, sub(X=1, Z="x")))),
        ),
        ("P(Y=1 | do(X=1), do(Z=0))", Query((Atom("Y", 1, sub(X=1, Z=0)),))),
        ("P(Y=y | do(X=x'))", Query((Atom("Y", "y", sub(X="x'")),))),
        ("P(X=1 | do(X=1))", Query((Atom("X", 1, sub(X=1)),))),
        # do is a keyword only before "(".
        ("P(do=1 | `do`_{X=1}=0)", Query((Atom("do", 1),), (Atom("do", 0, sub(X=1)),))),
        ("P(Y=do | do(do=0))", Query((Atom("Y", "do", sub(do=0)),))),
        ("P(Y_{do=1}=1)", Query((Atom("Y", 1, sub(do=1)),))),
    ],
)
def test_parse_query(text, expected):
    assert parse_query(text) == expected
    assert parse(text) == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("P(Y_{X=1}=1) - P(Y_{X=0}=1)", ((1, Y1), (-1, Y0))),
        ("0.5 * P(Y_{X=1}=1) + 0.5 * P(Y_{X=0}=1)", ((Fraction(1, 2), Y1), (Fraction(1, 2), Y0))),
        ("-2P(Y_{X=1}=1)", ((-2, Y1),)),
        ("+P(Y_{X=1}=1) + 1e-1 * P(Y_{X=0}=1)", ((1, Y1), (Fraction(1, 10), Y0))),
        ("1/3 P(Y_{X=1}=1) - 0.5/2 * P(Y_{X=0}=1)", ((Fraction(1, 3), Y1), (Fraction(-1, 4), Y0))),
        ("P(Y_{X=1}=1) + P(Y_{X=1}=1)", ((2, Y1),)),
        ("P(Y_{X=1}=1) - P(Y_{X=1}=1) + P(Y_{X=0}=1)", ((1, Y0),)),
        ("0.1 P(Y=1) + 0.2 P(Y=1) - 0.3 P(Y=1)", ()),
        ("P(Y=1, X=0) - P(X=0, Y=1)", ()),
        ("P(Y=1) - P(Y=1)", ()),
        ("0", ()),
        ("0.0", ()),
        (
            "P(Y=1 | X=1) - P(Y=1 | X=0)",
            (
                (1, Query((Atom("Y", 1),), (Atom("X", 1),))),
                (-1, Query((Atom("Y", 1),), (Atom("X", 0),))),
            ),
        ),
    ],
)
def test_parse_expression(text, expected):
    assert parse_expression(text).terms == expected


def test_do_is_shorthand_for_subscripts():
    assert parse("P(Y=1 | do(X=1)) - P(Y_{X=1}=1)") == Expression(())
    ace = parse("P(Y=1 | do(X=1)) - P(Y=1 | do(X=0))")
    assert ace == parse("P(Y_{X=1}=1) - P(Y_{X=0}=1)")
    assert format(parse("P(Y=1 | do(X=1), Z=0)")) == "P(Y_{X=1}=1 | Z_{X=1}=0)"


def test_parse_returns_most_specific_type():
    assert isinstance(parse("P(Y=1)"), Query)
    assert isinstance(parse("1 * P(Y=1)"), Query)
    assert isinstance(parse("2 * P(Y=1)"), Expression)
    assert isinstance(parse("P(Y=1) - P(Y=0)"), Expression)
    assert parse("0") == Expression(())


# ---------------------------------------------------------------------------
# Round trip
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "node",
    [
        PNS,
        Query((Atom("Y", 1, sub(X=1)),), (Atom("X", 0), Atom("Y", 0))),
        Query((Atom("Y", 1, (Assignment("X", 0), Nested("M", sub(X=1)))),)),
        Query((Atom("my_var", 2, sub(X=1)),), (Atom("other var", 1),)),
        Expression(((1.0, PNS), (-0.25, Y1))),
        Expression(((-1.0, PNS),)),
        Expression(((0.1, PNS), (3.0, Y0))),
        Expression(((Fraction(1, 3), PNS), (Fraction(-22, 7), Y0))),
        Expression(()),
        Query((Atom("Y", "y'", sub(X="x")),), (Atom("Y", "y", sub(X="x'")), Atom("X", "x'"))),
        Query((Atom("Y", "my value", sub(X="1")),)),
        Expression(
            (
                (1, Query((Atom("Y", 1),), (Atom("X", 1),))),
                (-1, Query((Atom("Y", 1),), (Atom("X", 0),))),
            )
        ),
    ],
)
def test_round_trip(node):
    assert parse(format(node)) == node


def test_format_matches_notation():
    assert format(PNS) == "P(Y_{X=0}=0, Y_{X=1}=1)"
    assert format(Expression(((1.0, PNS), (-0.5, Y1)))) == (
        "P(Y_{X=0}=0, Y_{X=1}=1) - 0.5 * P(Y_{X=1}=1)"
    )
    assert format(Expression(((Fraction(1, 3), Y1),))) == "1/3 * P(Y_{X=1}=1)"
    assert format(parse("P(Y_{X=x}=y' | X=x')")) == "P(Y_{X=x}=y' | X=x')"
    assert format(Query((Atom("Y", "1"),))) == "P(Y=`1`)"
    assert format(Query((Atom("Y", 1, (Nested("M", sub(X=1)),)),))) == ("P(Y_{M_{X=1}}=1)")


def test_format_writes_empty_expression_as_zero_and_rejects_other_objects():
    assert format(Expression(())) == "0"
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
        ("P(Y=1 | Y_{X=0}=0, Y_{X=0}=1)", 19, "given twice"),
        ("P(X'=1)", 2, "Primes are only allowed"),
        ("P(Y_{X'=1}=1)", 5, "Primes are only allowed"),
        ("1/0 P(Y=1)", 2, "Division by zero"),
        ("1/ P(Y=1)", 3, "Expected a number"),
        ("2", 0, "can only be 0"),
        ("", 0, "Expected a query"),
        ("Y_{X=1} >= Y_{X=0}", 8, "Unexpected character"),
        ("P(Y_{W_{V_{U=0}}}=1)", 9, "one level of nested"),
        ("P(Y_{X=1}=1 | do(Z=0))", 2, "cannot be combined with subscripts"),
        ("P(Y=1 | do(X=1), Z_{X=1}=0)", 17, "cannot be combined with subscripts"),
        ("P(Y=1 | do(X=1, X=0))", 16, "given twice"),
        ("P(Y=1 | do(X=1), do(X=0))", 20, "given twice"),
        ("P(Y=1 | Z=0, do(X=1), Z=1)", 22, "given twice"),
        ("P(Y=1 | do(M_{X=0}))", 12, "only accepts assignments"),
        ("P(Y=1 | do())", 11, "variable name"),
        ("P(Y=1 | do(X=1)", 15, "Expected ')'"),
        ("P(do(X=1))", 2, "only allowed after '|'"),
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
