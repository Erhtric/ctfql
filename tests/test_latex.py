"""LaTeX output."""

import pytest

from ctfql import P, Variable, parse, to_latex


@pytest.mark.parametrize(
    "text, latex",
    [
        ("P(Y_{X=1}=1 | X=0, Y=0)", r"P(Y_{X=1}=1 \mid X=0, Y=0)"),
        ("P(Y | X)", r"P(Y \mid X)"),
        ("P_{trial}(Y=y')", r"P_{\text{trial}}(Y=y')"),
        ("P(Y_{X=1, M_{X=0}}=1)", r"P(Y_{M_{X=0}, X=1}=1)"),
        ("P(Y1_{X2=1}=y0')", r"P({Y_{1}}_{X_{2}=1}=y_{0}')"),
        ('P(Smoking="very_low")', r"P(\mathit{Smoking}=\text{very\_low})"),
        ("P(`my_var`=`a\\b^c~`)", None),
        ("P(Y>=2, Y<3)", r"P(Y < 3, Y \geq 2)"),
        ("P(Y_{X=1}>Y_{})", r"P(Y < Y_{X=1})"),
        ("P(Y!=0 or Y_{X=1}!=Y_{X=0})", r"P(Y \neq 0 \lor Y_{X=0} \neq Y_{X=1})"),
        ("P(not (A=1 and B=1 or C=1))", r"P(\lnot (C=1 \lor A=1 \land B=1))"),
        ("P((A=1 or B=1) and C=1 or D=1)", r"P(D=1 \lor C=1 \land (A=1 \lor B=1))"),
        ("P(not Y>2)", r"P(\lnot (Y > 2))"),
        ("P(not not Y=1)", r"P(\lnot (Y \neq 1))"),
        ("-1/3 P(Y=1) + 2 * P(Y=0) - 0.5", r"-\frac{1}{3} \, P(Y=1) + 2 \, P(Y=0) - \frac{1}{2}"),
        ("0", "0"),
        ("1", "1"),
        ("P(A) * (P(B) + P(C))", r"P(A) \, \left( P(B) + P(C) \right)"),
        ("(P(A) + P(B)) / P(C)", r"\frac{P(A) + P(B)}{P(C)}"),
        ("sum_{M=m, Z=k} P(M=m, Z=k)", r"\sum_{m, Z=k} P(M=m, Z=k)"),
        (
            "(sum_{A=a} P(A=a)) * sum_{B=b} P(B=b)",
            r"\left( \sum_{a} P(A=a) \right) \, \sum_{b} P(B=b)",
        ),
        ("sum_{A=a} (P(A=a) - P(B))", r"\sum_{a} \left( P(A=a) - P(B) \right)"),
    ],
)
def test_latex(text, latex):
    result = to_latex(parse(text))
    if latex is not None:
        assert result == latex
    assert result.count("{") == result.count("}")


def test_special_characters_are_escaped():
    assert to_latex(P(Variable("a_b{%"))) == r"P(\text{a\_b\{\%})"
    assert to_latex(P(Variable("\\^\n~"))) == (
        r"P(\text{\textbackslash{}\textasciicircum{} \textasciitilde{}})"
    )


def test_parts_and_other_objects():
    product = parse("P(A) * P(B)").terms[0][1]
    assert to_latex(product) == r"P(A) \, P(B)"
    for other in ("P(Y=1)", parse("P(Y=1)").atoms[0], 1):
        with pytest.raises(TypeError, match="Cannot write"):
            to_latex(other)
