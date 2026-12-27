"""Parsing, formatting and error reporting."""

import re
from fractions import Fraction

import pytest

from ctfql import (
    And,
    Assignment,
    Atom,
    Expression,
    Nested,
    Not,
    Or,
    Query,
    QuerySyntaxError,
    format,
    parse,
    parse_expression,
    parse_query,
    tree,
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
        (
            "P(Y_{X=1}=1 | X=0, Y=0)",
            Query((Atom("Y", 1, sub(X=1)),), (Atom("X", 0), Atom("Y", 0))),
        ),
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
        ("P(P_{X=1}=1)", Query(atoms=(Atom("P", 1, sub(X=1)),))),
        ("P(Y=1 | do(X=1))", Y1),
        # do applies to the evidence too.
        (
            "P(Y=1 | do(X=1), Z=0)",
            Query((Atom("Y", 1, sub(X=1)),), (Atom("Z", 0, sub(X=1)),)),
        ),
        (
            "P(Y=1 | Z=0, do(X=1))",
            Query((Atom("Y", 1, sub(X=1)),), (Atom("Z", 0, sub(X=1)),)),
        ),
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


A, B, C = Atom("A", 1), Atom("B", 1), Atom("C", 1)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("P(A=1 or B=1)", Query((Or((A, B)),))),
        ("P(not A=1)", Query((Not(A),))),
        ("P(not not A=1)", Query((Not(Not(A)),))),
        # Precedence: not, and, or, comma.
        ("P(A=1 or B=1 and C=1)", Query((Or((A, And((B, C)))),))),
        ("P((A=1 or B=1) and C=1)", Query((Or((A, B)), C))),
        ("P(A=1 or B=1, C=1)", Query((Or((A, B)), C))),
        ("P(not A=1 or B=1)", Query((Or((Not(A), B)),))),
        ("P(not (A=1 or B=1))", Query((Not(Or((A, B))),))),
        ("P(not (A=1 and B=1))", Query((Not(And((A, B))),))),
        # A top-level "and" is the comma, and redundant parentheses leave no trace.
        ("P(A=1 and B=1)", Query((A, B))),
        ("P(((A=1)) and (B=1 and C=1))", Query((A, B, C))),
        ("P(A=1 or (B=1 or C=1))", Query((Or((A, B, C)),))),
        # Evidence.
        ("P(A=1 | B=1 or not C=1)", Query((A,), (Or((B, Not(C))),))),
        ("P(A=1 | B=1 and C=1)", Query((A,), (B, C))),
        ("P(A=1 | B=0 or B=1)", Query((A,), (Or((Atom("B", 0), B)),))),
        # do reaches every atom of a formula.
        (
            "P(A=1 or not B=1 | do(X=1), C=1 or B=1)",
            Query(
                (Or((Atom("A", 1, sub(X=1)), Not(Atom("B", 1, sub(X=1))))),),
                (Or((Atom("B", 1, sub(X=1)), Atom("C", 1, sub(X=1)))),),
            ),
        ),
        # and, or and not are still names wherever an operator cannot stand.
        ("P(not=1)", Query((Atom("not", 1),))),
        ("P(not not=1)", Query((Not(Atom("not", 1)),))),
        ("P(not_{X=1}=not)", Query((Atom("not", "not", sub(X=1)),))),
        (
            "P(or=or or and=and and `not`=1)",
            parse("P(`or`=`or` or (`and`=`and` and not=1))"),
        ),
    ],
)
def test_parse_logical_expressions(text, expected):
    assert parse(text) == expected
    assert parse(format(expected)) == expected


@pytest.mark.parametrize(
    "text",
    [
        "P(A=1 or B=1 and C=1)",
        "P((A=1 or B=1) and C=1 or D=1)",
        "P(C=1, A=1 or B=1 | not (D=1 and E=1), F=1 or G=1)",
        "P(not (A=1 or B=1))",
    ],
)
def test_format_writes_only_needed_parentheses(text):
    assert format(parse(text)).count("(") == text.count("(")
    assert parse(format(parse(text))) == parse(text)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("P(Y_{X=1}=1) - P(Y_{X=0}=1)", ((1, Y1), (-1, Y0))),
        (
            "0.5 * P(Y_{X=1}=1) + 0.5 * P(Y_{X=0}=1)",
            ((Fraction(1, 2), Y1), (Fraction(1, 2), Y0)),
        ),
        ("-2P(Y_{X=1}=1)", ((-2, Y1),)),
        ("+P(Y_{X=1}=1) + 1e-1 * P(Y_{X=0}=1)", ((1, Y1), (Fraction(1, 10), Y0))),
        (
            "1/3 P(Y_{X=1}=1) - 0.5/2 * P(Y_{X=0}=1)",
            ((Fraction(1, 3), Y1), (Fraction(-1, 4), Y0)),
        ),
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
        Query(
            (Atom("Y", "y'", sub(X="x")),),
            (Atom("Y", "y", sub(X="x'")), Atom("X", "x'")),
        ),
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


def test_tree_draws_every_kind_of_node():
    node = parse(
        "P(Y_{X=1, M_{X=0}}=y' or not `my_var`=0 and Z=1 | X=0, Z=`a b`)"
        " - 0.5 * P(Y=1) + 1/3 P(Y=0)"
    )
    assert tree(node).splitlines() == [
        "Expression",
        "├── 1 * Query",
        "│   ├── atoms",
        "│   │   └── Or",
        "│   │       ├── Atom Y=y'",
        "│   │       │   ├── Nested M",
        "│   │       │   │   └── Assignment X=0",
        "│   │       │   └── Assignment X=1",
        "│   │       └── And",
        "│   │           ├── Atom Z=1",
        "│   │           └── Not",
        "│   │               └── Atom `my_var`=0",
        "│   └── evidence",
        "│       ├── Atom X=0",
        "│       └── Atom Z=`a b`",
        "├── -0.5 * Query",
        "│   └── atoms",
        "│       └── Atom Y=1",
        "└── 1/3 * Query",
        "    └── atoms",
        "        └── Atom Y=0",
    ]


def test_tree_accepts_parts_and_rejects_other_objects():
    assert tree(Not(Atom("Y", 1))) == "Not\n└── Atom Y=1"
    assert tree(Assignment("X", 1)) == "Assignment X=1"
    assert tree(Expression(())) == "Expression (empty)"
    with pytest.raises(TypeError):
        tree("P(Y=1)")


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
        ("1/", 2, "Expected a query"),
        ("2 3", 2, "Unexpected"),
        ("P(Y=1) / 0", 9, "Division by zero"),
        ("P(Y=1) / (P(X=1) - P(X=1))", 9, "Division by zero"),
        ("(P(Y=1)", 7, "Expected ')'"),
        ("P(Y=1) * ", 9, "Expected a query"),
        ("P(Y=1) 2", 7, "Unexpected"),
        ("sum P(Y=1)", 4, "Expected '_'"),
        ("sum_{} P(Y=1)", 5, "variable name"),
        ("sum_{M} P(Y=1)", 6, "Expected '='"),
        ("sum_{M=1} P(Y=1)", 7, "Expected a symbol to sum over"),
        ("sum_{M=m, X=m} P(Y=1)", 12, "given twice"),
        ("sum_{M=m}", 9, "Expected a query"),
        ("P_{X=1}(Y=1)", 4, "Expected '}'"),
        ("P_{}(Y=1)", 3, "variable name"),
        ("(" * 101 + "P(Y=1)" + ")" * 101, 100, "nested more than"),
        ("P(Y=1)" + "/P(X=1)" * 101, 707, "nested more than"),
        ("sum_{M=m} " * 101 + "P(Y=1)", 1000, "nested more than"),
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
        ("P(A=1 or)", 8, "variable name"),
        ("P(A=1 or B=1", 12, "Expected ')'"),
        ("P((A=1 or B=1)", 14, "Expected ')'"),
        ("P(not)", 5, "variable name"),
        ("P(A=1 B=1)", 6, "Expected ')'"),
        ("P(A=1 `or` B=1)", 6, "Expected ')'"),
        ("P(A=1 | B=1 and B=0)", 16, "given twice"),
        ("P(A=1 | B=1, C=1 and B=0)", 21, "given twice"),
        ("P(A=1 | (do(X=1)))", 9, "as a separate condition"),
        (
            "P(A=1 | do(X=1), B=1 or not C_{X=0}=1)",
            28,
            "cannot be combined with subscripts",
        ),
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


def test_zeros_before_an_exponent_do_not_count_as_size():
    assert parse("1e00001 P(Y=1)") == parse("10 P(Y=1)")
    assert parse("1e-00001 P(Y=1)") == parse("1/10 P(Y=1)")
    assert parse("1e000000 P(Y=1)") == parse("P(Y=1)")
    with pytest.raises(QuerySyntaxError, match="too large"):
        parse("1e0000100000 P(Y=1)")


def test_parse_query_rejects_expressions():
    with pytest.raises(QuerySyntaxError, match="parse_expression"):
        parse_query("P(Y=1) - P(Y=0)")


# -- robustness against hostile input ----------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "1e100000000 P(Y=1)",
        "1e-100000000 P(Y=1)",
        "1e" + "9" * 5000 + " P(Y=1)",
        "1" + "0" * 5000 + " P(Y=1)",
        "1/" + "9" * 5000 + " P(Y=1)",
        "P(Y=" + "1" * 5000 + ")",
    ],
)
def test_oversized_numbers_are_syntax_errors(text):
    with pytest.raises(QuerySyntaxError, match="Number too large"):
        parse(text)


def test_large_but_reasonable_numbers_still_work():
    node = parse("1e3000 P(Y=1)")
    assert parse(format(node)) == node
    assert parse(f"P(Y={'1' * 3000})").atoms[0].value == int("1" * 3000)


@pytest.mark.parametrize("opening", ["(", "not "])
def test_deep_nesting_is_a_syntax_error(opening):
    closing = ")" if opening == "(" else ""
    text = "P(" + opening * 5000 + "Y=1" + closing * 5000 + ")"
    with pytest.raises(QuerySyntaxError, match="nested more than"):
        parse(text)
    ok = "P(" + opening * 90 + "Y=1" + closing * 90 + ")"
    assert parse(ok) is not None


@pytest.mark.parametrize("text", ["P(Y=٣)", "P(Y=１)", "٣ P(Y=1)", "P(Y=1) + ٣ P(Y=0)"])
def test_only_ascii_digits_are_numbers(text):
    with pytest.raises(QuerySyntaxError, match="Unexpected character"):
        parse(text)


def test_syntax_error_survives_pickle_and_copy():
    import copy
    import pickle

    with pytest.raises(QuerySyntaxError) as info:
        parse("P(Y_{X=1}=1 | X=0")
    for clone in (pickle.loads(pickle.dumps(info.value)), copy.copy(info.value)):
        assert isinstance(clone, QuerySyntaxError)
        assert (clone.message, clone.text, clone.position) == (
            info.value.message,
            info.value.text,
            info.value.position,
        )
        assert str(clone) == str(info.value)


def test_syntax_error_shows_only_the_offending_line():
    text = "P(Y=1,\n  Z=@)"
    with pytest.raises(QuerySyntaxError) as info:
        parse(text)
    lines = str(info.value).splitlines()
    assert lines[-2] == "    Z=@)"
    assert lines[-1].index("^") == lines[-2].index("@")
    assert info.value.position == text.index("@")
    assert info.value.text == text


def test_tree_keeps_one_line_per_node_for_names_with_newlines():
    drawing = tree(Query((Atom("a\nb", 1), Atom("c", 1))))
    assert drawing.count("\n") == 3
    assert "`a\\nb`" in drawing


def test_expression_with_one_unit_term_is_written_like_its_query():
    # The documented exception to parse(format(node)) == node.
    query = parse("P(Y=1)")
    expression = Expression(((Fraction(1), query),))
    assert format(expression) == format(query)
    assert parse(format(expression)) == query != expression


@pytest.mark.parametrize(
    "weight, text",
    [
        (Fraction(1, 8), "0.125"),
        (Fraction(7, 40), "0.175"),
        (Fraction(3, 1), "3"),
        (Fraction(1, 3), "1/3"),
        (Fraction(1, 6), "1/6"),
        (Fraction(1, 3**5000), "1/" + str(3**5000)),
        (Fraction(1, 2**300), "0." + str(5**300).rjust(300, "0")),
    ],
)
def test_weights_are_written_as_exact_decimals_when_possible(weight, text):
    query = parse("P(Y=1)")
    assert format(Expression(((weight, query),))) == f"{text} * P(Y=1)"
