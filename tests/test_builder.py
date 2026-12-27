"""Queries built from objects equal the ones parsed from text."""

import pytest

from ctfql import P, Variable, parse, variables

X, Y, M, W = variables("X", "Y", "M", "W")
Y1 = Y.subscript(X.equals(1)).equals(1)
Y0 = Y.subscript(X.equals(0)).equals(1)


@pytest.mark.parametrize(
    "built, text",
    [
        (P(Y.equals(1)), "P(Y=1)"),
        (P(Y1, ~Y0), "P(Y_{X=1}=1, not Y_{X=0}=1)"),
        (P(Y1, given=X.equals(0)), "P(Y_{X=1}=1 | X=0)"),
        (P(Y1, given=[X.equals(0), Y.equals(0)]), "P(Y_{X=1}=1 | X=0, Y=0)"),
        (P(Y1 | Y0, given=~X.equals(0)), "P(Y_{X=1}=1 or Y_{X=0}=1 | not X=0)"),
        (P(Y.subscript(X.equals("x")).equals("y'")), "P(Y_{X=x}=y')"),
        (
            P(Y.subscript(X.equals(1), M.subscript(X.equals(0))).equals(1)),
            "P(Y_{X=1, M_{X=0}}=1)",
        ),
        (P(Variable("my_var").equals(1)), "P(`my_var`=1)"),
        (P(Y1) - P(Y0) / 2, "P(Y_{X=1}=1) - 0.5 * P(Y_{X=0}=1)"),
    ],
)
def test_builder_matches_text(built, text):
    assert built == parse(text)


def test_builder_objects_compare_by_value():
    assert X == Variable("X") and X != Y
    a, b = X.equals(1), M.equals(0)
    assert Y.subscript(a, b) == Y.subscript(b, a)


@pytest.mark.parametrize(
    "build, message",
    [
        (lambda: Variable(""), "non-empty string"),
        (lambda: Y.subscript(), "at least one intervention"),
        (lambda: Y.subscript(X), "must be an atom without a subscript"),
        (lambda: Y.subscript(Y1), "must be an atom without a subscript"),
        (lambda: Y.subscript(~X.equals(1)), "must be an atom without a subscript"),
        (lambda: Y.subscript(X.equals(0), X.equals(1)), "more than once"),
        (lambda: Y.subscript(M.subscript(W.subscript(X.equals(0)))), "one level"),
        (lambda: P(), "at least one atom"),
        (lambda: P("Y"), "tuples of formulas"),
    ],
)
def test_invalid_builds_raise(build, message):
    with pytest.raises(ValueError, match=message):
        build()
