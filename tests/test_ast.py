"""Validation of syntax-tree nodes built directly in Python."""

import pytest

from ctfql import Assignment, Atom, Expression, Monotonicity, Potential, Query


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
        (lambda: Atom("Y", 1, (Assignment("X", 0), Assignment("X", 1))), "more than once"),
        (lambda: Assignment("M", Potential("W", sub(X=1))), "potential of M"),
        (lambda: Potential("M", ()), "non-empty subscript"),
        (lambda: Potential("M", (Assignment("W", Potential("W", sub(X=1))),)), "one level"),
        (lambda: Query(()), "at least one atom"),
        (lambda: Query((Atom("Y", 1),), (Atom("X", 0, sub(Z=1)),)), "cannot have interventions"),
        (lambda: Query((Atom("Y", 1),), (Atom("X", 0), Atom("X", 1))), "more than once"),
        (lambda: Expression(((1.0, "P(Y=1)"),)), "(weight, Query)"),
        (
            lambda: Expression(
                ((1.0, Query((Atom("Y", 1),), (Atom("X", 0),))), (1.0, Query((Atom("Y", 1),))))
            ),
            "same evidence",
        ),
        (lambda: Monotonicity("Y", upper=(), lower=sub(X=0)), "cannot be empty"),
        (lambda: Monotonicity("Y", upper=sub(X=1), lower=sub(X=1)), "same interventions"),
        (
            lambda: Monotonicity(
                "Y", upper=(Assignment("M", Potential("M", sub(X=1))),), lower=sub(M=0)
            ),
            "nested",
        ),
    ],
)
def test_invalid_nodes_raise(build, message):
    with pytest.raises(ValueError, match=message.replace("(", r"\(").replace(")", r"\)")):
        build()


def test_expression_merges_and_drops_zero_terms():
    q1, q2 = Query((Atom("Y", 1),)), Query((Atom("Y", 0),))
    assert Expression(((1, q1), (2.5, q2), (-1, q1))).terms == ((2.5, q2),)


def test_evidence_order_does_not_matter_for_consistency():
    a = Query((Atom("Y", 1),), (Atom("X", 0), Atom("Z", 1)))
    b = Query((Atom("Y", 0),), (Atom("Z", 1), Atom("X", 0)))
    assert len(Expression(((1.0, a), (1.0, b))).terms) == 2


def test_nodes_are_hashable_and_immutable():
    q = Query((Atom("Y", 1, sub(X=1)),))
    assert {q: 1}[Query((Atom("Y", 1, sub(X=1)),))] == 1
    with pytest.raises(AttributeError):
        q.atoms = ()
