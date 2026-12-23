"""Validation of syntax-tree nodes built directly in Python."""

from fractions import Fraction

import pytest

from ctfql import Assignment, Atom, Expression, Potential, Query


def sub(**assignments):
    return tuple(Assignment(k, v) for k, v in assignments.items())


@pytest.mark.parametrize(
    "build, message",
    [
        (lambda: Atom("", 1), "non-empty string"),
        (lambda: Atom("Y`", 1), "without backticks"),
        (lambda: Atom("Y", -1), "non-negative integer"),
        (lambda: Atom("Y", True), "non-negative integer"),
        (lambda: Atom("Y", 1.0), "non-negative integer"),
        (lambda: Atom("Y", ""), "non-empty symbol"),
        (lambda: Atom("Y", "y`"), "without backticks"),
        (lambda: Atom("Y", 1, (Assignment("X", 0), Assignment("X", 1))), "more than once"),
        (lambda: Assignment("M", Potential("W", sub(X=1))), "potential of M"),
        (lambda: Potential("M", ()), "non-empty subscript"),
        (lambda: Potential("M", (Assignment("W", Potential("W", sub(X=1))),)), "one level"),
        (lambda: Query(()), "at least one atom"),
        (lambda: Query((Atom("Y", 1),), (Atom("X", 0), Atom("X", 1))), "more than once"),
        (
            lambda: Query(
                (Atom("Y", 1),), (Atom("X", 0, sub(Z=1, W=0)), Atom("X", 1, sub(W=0, Z=1)))
            ),
            "more than once",
        ),
        (lambda: Expression(((1.0, "P(Y=1)"),)), "(weight, Query)"),
        (lambda: Expression(((float("nan"), Query((Atom("Y", 1),))),)), "finite number"),
        (lambda: Expression(((True, Query((Atom("Y", 1),))),)), "finite number"),
    ],
)
def test_invalid_nodes_raise(build, message):
    with pytest.raises(ValueError, match=message.replace("(", r"\(").replace(")", r"\)")):
        build()


def test_expression_merges_and_drops_zero_terms():
    q1, q2 = Query((Atom("Y", 1),)), Query((Atom("Y", 0),))
    assert Expression(((1, q1), (2.5, q2), (-1, q1))).terms == ((Fraction(5, 2), q2),)


def test_weights_are_exact():
    q = Query((Atom("Y", 1),))
    assert Expression(((0.1, q), (0.2, q), (-0.3, q))).terms == ()
    assert Expression(((Fraction(1, 3), q),)).terms == ((Fraction(1, 3), q),)
    assert isinstance(Expression(((1, q),)).terms[0][0], Fraction)


def test_nodes_are_canonical():
    assert Atom("Y", 1, sub(X=1, M=0)) == Atom("Y", 1, sub(M=0, X=1))
    assert Atom("Y", 1, sub(Z=0, A=1)).subscript == sub(A=1, Z=0)
    assert Query((Atom("Y", 1), Atom("X", 0))) == Query((Atom("X", 0), Atom("Y", 1)))
    assert Query((Atom("Y", 1),), (Atom("Z", 1), Atom("X", 0))).evidence == (
        Atom("X", 0),
        Atom("Z", 1),
    )
    # Integers and symbols sort without comparing an int with a str.
    assert Query((Atom("Y", "y"), Atom("Y", 1))).atoms == (Atom("Y", 1), Atom("Y", "y"))


def test_reordered_queries_merge():
    a = Query((Atom("Y", 1), Atom("X", 0)))
    b = Query((Atom("X", 0), Atom("Y", 1)))
    assert Expression(((1, a), (-1, b))).terms == ()


def test_expression_equality_ignores_term_order():
    q1, q2 = Query((Atom("Y", 1),)), Query((Atom("Y", 0),))
    assert Expression(((1, q1), (2, q2))) == Expression(((2, q2), (1, q1)))
    assert hash(Expression(((1, q1), (2, q2)))) == hash(Expression(((2, q2), (1, q1))))
    assert Expression(((1, q1), (2, q2))) != Expression(((2, q1), (1, q2)))


def test_terms_may_have_different_and_counterfactual_evidence():
    a = Query((Atom("Y", 1),), (Atom("X", 1),))
    b = Query((Atom("Y", 1),), (Atom("X", 0),))
    c = Query((Atom("Y", 1, sub(X=1)),), (Atom("Y", 0, sub(X=0)), Atom("X", 0)))
    assert len(Expression(((1, a), (-1, b), (1, c))).terms) == 3


def test_symbolic_values():
    atom = Atom("Y", "y'", (Assignment("X", "x"),))
    assert atom.value == "y'" and atom.subscript[0].value == "x"


def test_nodes_are_hashable_and_immutable():
    q = Query((Atom("Y", 1, sub(X=1)),))
    assert {q: 1}[Query((Atom("Y", 1, sub(X=1)),))] == 1
    with pytest.raises(AttributeError):
        q.atoms = ()
