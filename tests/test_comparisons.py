"""Comparisons, the empty subscript and categories."""

import copy
import pickle
import random
import re

import pytest
from test_adapter import Evaluator, Minimal

from ctfql import (
    And,
    Assignment,
    Atom,
    Category,
    Comparison,
    Nested,
    Not,
    Or,
    P,
    PotentialOutcome,
    Query,
    QuerySyntaxError,
    UnknownVariableError,
    UnsupportedError,
    format,
    parse,
    sum_over,
    tree,
    variables,
)

X, Y, M, S = variables("X", "Y", "M", "S")
Y1, Y0 = Y.subscript(X.equals(1)), Y.subscript(X.equals(0))


@pytest.mark.parametrize(
    "text, query, written",
    [
        ("P(Y>=2)", P(Y.at_least(2)), "P(Y>=2)"),
        ("P(Y > 2)", P(Y.greater_than(2)), "P(Y>2)"),
        ("P(Y<=2)", P(Y.at_most(2)), "P(Y<=2)"),
        ("P(Y_{X=1}<2)", P(Y1.less_than(2)), "P(Y_{X=1}<2)"),
        ("P(Y<y)", P(Y.less_than("y")), "P(Y<y)"),
        ("P(Y!=0)", P(~Y.equals(0)), "P(not Y=0)"),
        ("P(Y_{X=1} > Y_{X=0})", P(Y1.greater_than(Y0)), "P(Y_{X=0}<Y_{X=1})"),
        ("P(Y_{X=1} <= Y_{X=0})", P(Y1.at_most(Y0)), "P(Y_{X=1}<=Y_{X=0})"),
        ("P(Y_{X=1} = Y_{X=0})", P(Y1.equals(Y0)), "P(Y_{X=0}=Y_{X=1})"),
        ("P(Y_{X=1} != Y_{X=0})", P(~Y1.equals(Y0)), "P(not Y_{X=0}=Y_{X=1})"),
        ("P(Y_{X=1} > Y_{})", P(Y1.greater_than(Y)), "P(Y_{}<Y_{X=1})"),
        ("P(Y < Y_{X=1})", P(Y.less_than(Y1)), "P(Y_{}<Y_{X=1})"),
        ("P(X = Y_{})", P(X.equals(Y)), "P(X_{}=Y_{})"),
        ("P(Y_{}=1)", P(Y.equals(1)), "P(Y=1)"),
        ("P(Y_{}>1)", P(Y.greater_than(1)), "P(Y>1)"),
        ("P(Y=1 | Y>=1, Y<3)", P(Y.equals(1), given=[Y.at_least(1), Y.less_than(3)]), None),
        ("P(Y>=2 | do(X=1), M!=0)", parse("P(Y_{X=1}>=2 | not M_{X=1}=0)"), None),
        ('P(S="low")', P(S.equals(Category("low"))), 'P(S="low")'),
        ('P(S >= "very low")', P(S.at_least(Category("very low"))), 'P(S>="very low")'),
        ('P(Y=1 | do(S="low"))', parse('P(Y_{S="low"}=1)'), 'P(Y_{S="low"}=1)'),
        ("P(not>=2 or not!=1)", None, None),  # a variable can still be named "not"
    ],
)
def test_text_objects_and_format_agree(text, query, written):
    parsed = parse(text)
    assert query is None or parsed == query
    assert written is None or format(parsed) == written
    assert parse(format(parsed)) == parsed


def test_the_nodes():
    assert parse("P(Y_{X=1}>Y_{})").atoms == (
        Comparison(PotentialOutcome("Y"), "<", PotentialOutcome("Y", (Assignment("X", 1),))),
    )
    assert parse("P(Y_{X=1}>Y)").atoms[0].right == "Y"  # a bare name is still a symbol
    assert parse("P(Y!=0)").atoms == (Not(Atom("Y", 0)),)
    values = [parse(f"P(S={v})").atoms[0].value for v in ("low", "`low`", '"low"', '"1"', "1")]
    assert values == ["low", "low", Category("low"), Category("1"), 1]
    assert len(set(values)) == 4


def test_equality_ignores_the_direction():
    a, b = Y1.greater_than(Y0), Y0.less_than(Y1)
    assert a == b and hash(a) == hash(b)
    assert Y1.equals(Y0) == Y0.equals(Y1)
    assert Y1.greater_than(Y0) != Y1.less_than(Y0)
    assert Y.at_least(2) != Y.greater_than(1)  # no algebra


@pytest.mark.parametrize(
    "text, position, message",
    [
        ("P(Y>)", 4, "Expected a value"),
        ("P(Y>=-1)", 5, "Expected a value"),
        ("P(0<Y)", 2, "variable name"),
        ("P(Y>1>0)", 5, "Expected ')'"),
        ("P(Y_{X=1}", 9, "Expected '='"),
        ("P(Y_{X>1}=1)", 6, "Expected '='"),
        ("P(Y=1 | do(X!=1))", 12, "Expected '='"),
        ("P(Y_{M_{}}=1)", 8, "variable name"),
        ("P(Y ! 1)", 4, "Unexpected character '!'"),
        ('P(S="low)', 4, "Unexpected character"),
        ('P(S="")', 4, "Unexpected character"),
        ('P("S"=1)', 2, "variable name"),
        ('sum_{S="low"} P(S=1)', 7, "Expected a symbol to sum over"),
        ("P(Y_{}=1 | do(X=1))", 2, "cannot be combined with subscripts"),
        ("P(Y>Y_{} | do(X=1))", 2, "cannot be combined with subscripts"),
        ("P(Y=1 | Y_{}=1, Y=0)", 16, "given twice"),
        ("P(Y>Y'_{})", 4, "Primes are only allowed"),
    ],
)
def test_syntax_errors(text, position, message):
    with pytest.raises(QuerySyntaxError, match=re.escape(message)) as info:
        parse(text)
    assert info.value.position == position


@pytest.mark.parametrize(
    "build, message",
    [
        (lambda: Comparison(PotentialOutcome("Y"), "=", 1), "Use an Atom"),
        (lambda: Comparison(PotentialOutcome("Y"), "!=", 1), "operator must be one of"),
        (lambda: Comparison(PotentialOutcome("Y"), ["<"], 1), "operator must be one of"),
        (lambda: Comparison("Y", "<", 1), "must be a PotentialOutcome"),
        (lambda: Y.less_than(-1), "non-negative"),
        (lambda: Y.less_than(X.equals(1)), "non-negative"),
        (lambda: Category(""), "non-empty"),
        (lambda: Category('a"b'), "double quotes"),
        (lambda: Category(1), "non-empty string"),
        (lambda: Y.subscript(), "at least one intervention"),
        (lambda: Y.subscript(X.less_than(1)), "must be an atom"),
        (lambda: sum_over(S.equals(Category("low")), of=P(S.equals(1))), "with a symbol"),
    ],
)
def test_invalid_nodes(build, message):
    with pytest.raises(ValueError, match=message):
        build()


def test_tree():
    assert tree(parse('P(Y_{X=1}>Y_{} or S="low" | Y_{X=1}>=2)')) == (
        """\
Query
├── atoms
│   └── Or
│       ├── Atom S="low"
│       └── Comparison <
│           ├── PotentialOutcome Y
│           └── PotentialOutcome Y
│               └── Assignment X=1
└── evidence
    └── Comparison Y>=2
        └── Assignment X=1"""
    )


def test_pickle_and_copy():
    query = parse('P(Y_{X=1}>Y_{}, S>="low")')
    assert pickle.loads(pickle.dumps(query)) == copy.deepcopy(query) == query


def test_random_formulas_round_trip():
    rng = random.Random(7)
    names = ["X", "Y", "not", "do", "my var"]

    def value():
        return rng.choice([0, 12, "x'", "Y", "a b", "or", Category("low"), Category("`_{}, '")])

    def interventions():
        chosen = rng.sample(names, rng.randint(0, 2))
        return tuple(
            Nested(n, (Assignment("Z", value()),)) if rng.random() < 0.3 else Assignment(n, value())
            for n in chosen
        )

    def formula(depth):
        kind = rng.randint(0, 5) if depth else rng.randint(0, 2)
        if kind == 0:
            return Atom(rng.choice(names), value(), interventions())
        if kind <= 2:
            left, right = (PotentialOutcome(rng.choice(names), interventions()) for _ in "lr")
            if kind == 1:
                return Comparison(left, rng.choice(["<", "<=", ">", ">="]), value())
            return Comparison(left, rng.choice(["=", "<", "<=", ">", ">="]), right)
        if kind == 3:
            return Not(formula(depth - 1))
        return (And if kind == 4 else Or)((formula(depth - 1), formula(depth - 1)))

    for _ in range(3000):
        free = PotentialOutcome(rng.choice(names), interventions())
        query = Query((formula(3), free), (Not(formula(2)), free))
        assert parse(format(query)) == query
        assert Query(query.atoms[::-1], query.evidence) == query
        assert tree(query)


# ---------------------------------------------------------------------------
# Adapters
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, message",
    [
        ("P(Y>=2)", "comparisons: Y>=2"),
        ("P(Y_{X=1}>Y_{X=0})", "comparisons: Y_{X=0}<Y_{X=1}"),
        ("P(Y!=0)", "'not': not Y=0"),
        ('P(S="low")', 'categories: S="low"'),
        ('P(Y_{S="low"}=1)', 'categories: Y_{S="low"}=1'),
    ],
)
def test_adapters_reject_what_they_do_not_declare(text, message):
    adapter = Minimal()
    with pytest.raises(UnsupportedError) as info:
        adapter.convert(parse(text))
    assert str(info.value) == f"Minimal does not support {message}"
    assert adapter.calls == 0


class Comparing(Minimal):
    def comparison(self, comparison):
        return comparison


@pytest.mark.parametrize(
    "text, message",
    [
        ("P(Y=1 | Y_{X=1}>Y_{})", "interventions in the evidence"),
        ("P(Y=1 | Y_{X=1}>2)", "interventions in the evidence"),
        ("P(Y_{M_{X=0}}>Y_{})", "nested"),
        ("P(Y>y)", "symbolic values"),
        ("P(Y_{X=x}>Y_{})", "symbolic values"),
        ('P(S>"low")', "categories"),
    ],
)
def test_supporting_comparisons_does_not_enable_the_rest(text, message):
    with pytest.raises(UnsupportedError, match=message):
        Comparing().convert(parse(text))
    assert Comparing().convert(parse("P(Y>1)")) == ([Y.greater_than(1)], [])


def test_comparisons_are_checked_against_the_model():
    class Bound(Comparing):
        def __init__(self):
            super().__init__()
            self.variables = {"X": {0, 1}, "Y": {0, 1, 2}}

        def check_value(self, variable, value):
            if value not in self.variables[variable]:
                raise ValueError(f"{variable} cannot be {value}")

    assert Bound().convert(parse("P(Y_{X=1}>Y_{})"))
    for text in ("P(W>1)", "P(Y>W_{})", "P(W<Y_{X=1})", "P(Y_{W=1}>Y_{})"):
        with pytest.raises(UnknownVariableError, match="'W'"):
            Bound().check(parse(text))
    for text in ("P(X>5)", "P(Y_{X=5}>Y_{})", "P(Y_{}<Y_{X=5})"):
        with pytest.raises(ValueError, match="X cannot be 5"):
            Bound().check(parse(text))


@pytest.mark.parametrize(
    "left, right",
    [
        ("P(Y_{X=1}>Y_{X=0})", "P(Y_{X=1}=1, Y_{X=0}=0)"),
        ("P(Y_{X=1}<=Y_{X=0})", "1 - P(Y_{X=1}=1, Y_{X=0}=0)"),
        ("P(Y_{X=1}=Y_{X=0})", "sum_{Y=k} P(Y_{X=1}=k, Y_{X=0}=k)"),
        ("P(Y_{X=1}!=Y_{X=0})", "1 - P(Y_{X=1}=Y_{X=0})"),
        ("P(Y>=1 | do(X=1))", "P(Y_{X=1}=1)"),
        ("P(Y_{X=1}>Y_{} | X=1)", "0"),  # consistency: with X=1 observed, Y_{X=1} is Y
        ('P(Y="yes" | X!="yes")', "P(Y=1 | X=0)"),
    ],
)
def test_the_meaning_of_comparisons(left, right):
    assert Evaluator().convert(parse(left)) == Evaluator().convert(parse(right))
