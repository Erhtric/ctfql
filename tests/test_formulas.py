"""Products, ratios, sums and sources: the formulas that identification algorithms return."""

import copy
import pickle
import random
from fractions import Fraction
from itertools import product as every
from math import prod

import pytest

import ctfql
from ctfql import (
    Assignment,
    Atom,
    Expression,
    P,
    Product,
    Query,
    Ratio,
    Sum,
    format,
    parse,
    parse_expression,
    sum_over,
    tree,
    variables,
)

X, Y, M, Z = variables("X", "Y", "M", "Z")
A, B, C = (Query((Atom(name, 1),)) for name in "ABC")
ONE = Product(())
OVER_M = (Assignment("M", "m"),)

BACK_DOOR = "sum_{Z=z} P(Y=y | X=x, Z=z) * P(Z=z)"
FRONT_DOOR = "sum_{M=m} P(M=m | X=x) * sum_{X=x'} P(X=x') * P(Y=y | M=m, X=x')"
CONDITIONAL = (
    "(sum_{M=m} P(M=m, X=x) * P(Y=y | M=m, Z=z)) / "
    "(sum_{M=m, Y=y'} P(M=m, X=x) * P(Y=y' | M=m, Z=z))"
)
COUNTERFACTUAL = "sum_{M=m} P(M_{X=x'}=m) * P(Y_{M=m, X=x}=y)"
TWO_SOURCES = "sum_{Z=z} P_{survey}(Z=z) * P_{trial}(Y_{X=x}=y | Z_{X=x}=z)"


def only(expression):
    """The single term of an expression."""
    ((weight, term),) = expression.terms
    assert weight == 1
    return term


# ---------------------------------------------------------------------------
# Text
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("text", [BACK_DOOR, FRONT_DOOR, CONDITIONAL, COUNTERFACTUAL, TWO_SOURCES])
def test_known_formulas_keep_their_text(text):
    assert format(parse(text)) == text


@pytest.mark.parametrize(
    "text, terms",
    [
        ("P(A=1) * P(B=1)", ((1, Product((A, B))),)),
        ("P(A=1) * (P(B=1) * P(C=1))", ((1, Product((A, B, C))),)),
        ("P(A=1) / P(B=1)", ((1, Ratio(A, B)),)),
        ("P(A=1) / P(B=1) / P(C=1)", ((1, Ratio(Ratio(A, B), C)),)),
        ("P(A=1) / (P(B=1) / P(C=1))", ((1, Ratio(A, Ratio(B, C))),)),
        ("P(A=1) / P(B=1) * P(C=1)", ((1, Product((Ratio(A, B), C))),)),
        ("P(A=1) * P(C=1) / P(B=1)", ((1, Ratio(Product((A, C)), B)),)),
        # Constants and weights.
        ("2", ((2, ONE),)),
        ("1 - P(A=1)", ((1, ONE), (-1, A))),
        ("1/P(A=1)", ((1, Ratio(ONE, A)),)),
        ("1/2 P(A=1) * P(B=1)", ((Fraction(1, 2), Product((A, B))),)),
        ("2 * P(A=1) * 3 * P(B=1) / 4", ((Fraction(3, 2), Product((A, B))),)),
        ("0 * P(A=1) * P(B=1)", ()),
        # Parentheses.
        ("(P(A=1) - P(B=1))", ((1, A), (-1, B))),
        ("2 * (P(A=1) - P(B=1))", ((2, A), (-2, B))),
        ("P(C=1) - (P(A=1) - P(B=1))", ((1, C), (-1, A), (1, B))),
        (
            "(P(A=1) + P(B=1)) * P(C=1)",
            ((1, Product((Expression(((1, A), (1, B))), C))),),
        ),
        # A sum runs to the end of its term, and weights leave it.
        (
            "sum_{M=m} P(A=1) * P(B=1) + P(C=1)",
            ((1, Sum(OVER_M, Product((A, B)))), (1, C)),
        ),
        (
            "sum_{M=m} (P(A=1) + P(B=1))",
            ((1, Sum(OVER_M, Expression(((1, A), (1, B))))),),
        ),
        ("(sum_{M=m} P(A=1)) * P(B=1)", ((1, Product((B, Sum(OVER_M, A)))),)),
        ("sum_{M=m} P(A=1) / P(B=1)", ((1, Sum(OVER_M, Ratio(A, B))),)),
        ("2 * sum_{M=m} 3 * P(A=1)", ((6, Sum(OVER_M, A)),)),
        ("sum_{M=m} 1", ((1, Sum(OVER_M, ONE)),)),
        (
            "P_{trial}(A=1) - P(A=1)",
            ((1, Query((Atom("A", 1),), source="trial")), (-1, A)),
        ),
        ("P(A=1) * P(B=1) - P(B=1) * P(A=1)", ()),
    ],
)
def test_parse(text, terms):
    expression = parse_expression(text)
    assert expression.terms == terms
    assert parse_expression(format(expression)) == expression


def test_text_and_python_group_the_same_way():
    p, q, r = "P(A=1)", "P(B=1)", "P(C=1)"
    names = {"p": A, "q": B, "r": C}
    for text in [
        "2 * (p + q) * r",
        "2 * ((p + q) * r)",
        "(p + q) * 2 * r",
        "r * (p + q) * 2",
        "2 * (p + q) / r",
        "p / q * r / 3",
        "(1 - p) * (1 - q)",
        "3 / (p + q)",
    ]:
        written = text.replace("p", "{p}").replace("q", "{q}").replace("r", "{r}")
        assert parse_expression(written.format(p=p, q=q, r=r)) == eval(text, names), text


def test_words_are_still_names():
    assert parse("P(sum=1)") == Query((Atom("sum", 1),))
    assert parse("P(P_{sum=1}=sum)") == Query((Atom("P", "sum", (Assignment("sum", 1),)),))
    query = parse("P_{`my trial`}(Y=1)")
    assert query.source == "my trial" and format(query) == "P_{`my trial`}(Y=1)"
    assert parse("P_{t}(Y=1 | do(X=1))").source == "t"


def test_parse_returns_a_query_only_for_a_single_query():
    assert isinstance(parse("(P(Y=1))"), Query)
    assert isinstance(parse("P_{trial}(Y=1)"), Query)
    for text in ["1", "P(Y=1) * P(X=1)", "sum_{M=m} P(M=m)", "P(Y=1) / P(X=1)"]:
        assert isinstance(parse(text), Expression)


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------


def test_nodes_are_canonical():
    assert Product((B, A)) == Product((A, B))
    assert Product((Product((C, A)), B)).factors == (A, B, C)
    ab, ba = Expression(((1, A), (2, B))), Expression(((2, B), (1, A)))
    assert Product((ab, C)) == Product((C, ba))
    assert hash(Product((ab, C))) == hash(Product((C, ba)))
    assert Ratio(Expression(((1, A),)), B) == Ratio(A, B)
    kinds = [
        A,
        Ratio(A, B),
        ab,
        Sum(OVER_M, A),
        Ratio(ONE, A),
        Sum(OVER_M, ab),
        Ratio(ab, ONE_MINUS),
    ]
    assert Product(tuple(kinds)) == Product(tuple(reversed(kinds)))


ONE_MINUS = Expression(((1, ONE), (-1, C)))


def test_sums_merge_unless_they_share_a_symbol():
    over_z, over_z_as_m = (Assignment("Z", "z"),), (Assignment("Z", "m"),)
    assert Sum(OVER_M, Sum(over_z, A)) == Sum(over_z, Sum(OVER_M, A)) == Sum(over_z + OVER_M, A)
    hidden = Sum(OVER_M, Sum(over_z_as_m, A))
    assert hidden.bindings == OVER_M and hidden.body == Sum(over_z_as_m, A)
    assert parse_expression(format(1 * hidden)) == 1 * hidden
    # One variable can be summed twice, with two symbols.
    assert len(Sum((Assignment("M", "m"), Assignment("M", "m'")), A).bindings) == 2
    # Symbols are part of the structure.
    assert parse("sum_{M=m} P(M=m)") != parse("sum_{M=k} P(M=k)")


def test_no_algebra():
    assert only(A / A) == Ratio(A, A)
    assert (A + B) * C != A * C + B * C


@pytest.mark.parametrize(
    "build, message",
    [
        (lambda: Product((A,)), "at least two factors"),
        (lambda: Product([A, B]), "must be a tuple"),
        (lambda: Product((A, "P(B=1)")), "must be a query"),
        (lambda: Product((A, Expression(()))), "cannot be a constant"),
        (lambda: Product((A, Expression(((2, B),)))), "weight of its own"),
        (lambda: Ratio(A, ONE), "cannot be a constant"),
        (lambda: Ratio(A, 2), "must be a query"),
        (lambda: Sum((), A), "at least one binding"),
        (lambda: Sum((Assignment("M", 1),), A), "Assignments of a symbol"),
        (
            lambda: Sum((Assignment("M", "m"), Assignment("X", "m")), A),
            "more than once",
        ),
        (lambda: Query((Atom("Y", 1),), source=""), "Source"),
        (lambda: Expression(((1, Expression(((1, A), (1, B)))),)), "Each term"),
        (lambda: sum_over(of=A), "at least one binding"),
        (lambda: sum_over(M.equals(1), of=A), "atoms with a symbol"),
        (lambda: sum_over(M, of=A), "atoms with a symbol"),
        (lambda: sum_over(M.equals("m"), of="A"), "needs a query"),
    ],
)
def test_invalid_nodes_raise(build, message):
    with pytest.raises(ValueError, match=message):
        build()


def test_division_by_zero():
    for bad in (lambda: A / (B - B), lambda: 1 / Expression(()), lambda: A * B / 0):
        with pytest.raises(ZeroDivisionError):
            bad()


def test_nodes_survive_pickle_and_copy():
    for text in [FRONT_DOOR, CONDITIONAL, TWO_SOURCES, "2 * (P(A=1) - 1) * P(B=1)"]:
        node = parse(text)
        assert pickle.loads(pickle.dumps(node)) == copy.deepcopy(node) == node


def test_tree():
    text = "1 - 2 * P_{trial}(A=1) / P(B=1) + sum_{M=m} P(A=1) * P(B=1)"
    assert tree(parse(text)).splitlines() == [
        "Expression",
        "├── 1 * Product (empty)",
        "├── -2 * Ratio",
        "│   ├── numerator",
        "│   │   └── Query from trial",
        "│   │       └── atoms",
        "│   │           └── Atom A=1",
        "│   └── denominator",
        "│       └── Query",
        "│           └── atoms",
        "│               └── Atom B=1",
        "└── 1 * Sum",
        "    ├── bindings",
        "    │   └── Assignment M=m",
        "    └── body",
        "        └── Product",
        "            ├── Query",
        "            │   └── atoms",
        "            │       └── Atom A=1",
        "            └── Query",
        "                └── atoms",
        "                    └── Atom B=1",
    ]


def test_builder_matches_text():
    x, y, m, other = X.equals("x"), Y.equals("y"), M.equals("m"), X.equals("x'")
    inner = sum_over(other, of=P(y, given=(m, other)) * P(other))
    assert sum_over(m, of=P(m, given=x) * inner) == parse(FRONT_DOOR)
    assert P(y, given=x, source="trial") == parse("P_{trial}(Y=y | X=x)")
    assert P(y, x) / P(x) == parse("P(Y=y, X=x) / P(X=x)")
    assert sum_over(m, of=2 * P(m)) == parse("2 * sum_{M=m} P(M=m)")


def random_value(rng, depth):
    """A random expression, made with the operators."""
    kind = rng.choice(["query", "number"] if depth == 0 else ["+", "-", "*", "*", "/", "sum"])
    if kind == "query":
        return 1 * Query((Atom(rng.choice("ABC"), 1),), source=rng.choice([None, None, "s"]))
    if kind == "number":
        return A * 0 + Fraction(rng.randint(-3, 3), rng.randint(1, 3))
    left = random_value(rng, depth - 1)
    if kind == "sum":
        return (
            sum_over(rng.choice([M, Z]).equals(rng.choice(["m", "z"])), of=left)
            if left.terms
            else left
        )
    right = random_value(rng, rng.randint(0, depth - 1))
    if kind == "/":
        return left / right if right.terms else left
    return {"+": left + right, "-": left - right, "*": left * right}[kind]


def test_random_expressions_round_trip():
    rng = random.Random(0)
    for _ in range(3000):
        expression = random_value(rng, rng.randint(1, 5))
        assert parse_expression(format(expression)) == expression, format(expression)


# ---------------------------------------------------------------------------
# Meaning: the front-door formula equals the interventional probability
# ---------------------------------------------------------------------------

# U is a hidden cause of X and Y. X affects Y only through M.
NOISE = {
    "U": Fraction(1, 3),
    "Ux": Fraction(1, 4),
    "Um": Fraction(1, 5),
    "Uy": Fraction(2, 5),
}
MODEL = {
    "X": lambda v, u: u["U"] ^ u["Ux"],
    "M": lambda v, u: v["X"] ^ u["Um"],
    "Y": lambda v, u: (v["M"] & u["Uy"]) | u["U"],
}


def solve(u, interventions):
    v = {}
    for name, equation in MODEL.items():
        v[name] = interventions[name] if name in interventions else equation(v, u)
    return v


def evaluate(node, env):
    """Evaluate conjunctive queries and formulas on MODEL; `env` gives the symbols their values."""
    if isinstance(node, Expression):
        return sum((w * evaluate(t, env) for w, t in node.terms), Fraction(0))
    if isinstance(node, Product):
        return prod((evaluate(f, env) for f in node.factors), start=Fraction(1))
    if isinstance(node, Ratio):
        return evaluate(node.numerator, env) / evaluate(node.denominator, env)
    if isinstance(node, Sum):
        symbols = [b.value for b in node.bindings]
        return sum(
            evaluate(node.body, env | dict(zip(symbols, values, strict=True)))
            for values in every([0, 1], repeat=len(symbols))
        )

    def holds(atom, u):
        interventions = {i.variable: env.get(i.value, i.value) for i in atom.subscript}
        return solve(u, interventions)[atom.variable] == env.get(atom.value, atom.value)

    joint = evidence = Fraction(0)
    for values in every([0, 1], repeat=len(NOISE)):
        u = dict(zip(NOISE, values, strict=True))
        weight = prod(p if u[name] else 1 - p for name, p in NOISE.items())
        if all(holds(e, u) for e in node.evidence):
            evidence += weight
            joint += weight * all(holds(a, u) for a in node.atoms)
    return joint / evidence


@pytest.mark.parametrize("x", [0, 1])
@pytest.mark.parametrize("y", [0, 1])
def test_front_door_formula_gives_the_interventional_probability(x, y):
    env = {"x": x, "y": y}
    truth = evaluate(ctfql.parse("P(Y=y | do(X=x))"), env)
    assert evaluate(parse(FRONT_DOOR), env) == truth
    assert evaluate(parse("P(Y=y | X=x)"), env) != truth  # confounded, so this is a real test
