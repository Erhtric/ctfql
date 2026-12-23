"""Tokenizer and recursive-descent parser for the query language.

Grammar (whitespace is ignored)::

    expression     := ["+" | "-"] term (("+" | "-") term)*
    term           := [NUMBER ["*"]] query
    query          := "P" "(" atom ("," atom)* ["|" assignment ("," assignment)*] ")"
    atom           := NAME [subscript] "=" INT
    subscript      := "_" "{" intervention ("," intervention)* "}"
    intervention   := NAME "=" INT | NAME flat_subscript    (the second form is nested)
    flat_subscript := "_" "{" NAME "=" INT ("," NAME "=" INT)* "}"
    assignment     := NAME "=" INT
    monotonicity   := NAME flat_subscript (">=" | "<=") NAME flat_subscript

NAME is a letter followed by letters and digits, or any text without backticks written between
backticks (`my_var`). "_" starts a subscript, so it cannot be part of a bare name. INT is a
non-negative integer; NUMBER (a weight) may also be a decimal or use an exponent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .ast import Assignment, Atom, Expression, Monotonicity, Node, Potential, Query
from .errors import QuerySyntaxError

__all__ = ["parse", "parse_query", "parse_expression", "parse_monotonicity"]


# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Token:
    kind: str  # NAME, NUMBER, OP or END
    value: str
    position: int


_TOKEN_RE = re.compile(
    r"""
    (?P<space>\s+)
    | (?P<number>\d+(?:\.\d*)?(?:[eE][+-]?\d+)? | \.\d+(?:[eE][+-]?\d+)?)
    | (?P<quoted>`[^`]+`)
    | (?P<name>[A-Za-z][A-Za-z0-9]*)
    | (?P<op>>=|<=|[_{}(),|=+\-*])
    """,
    re.VERBOSE,
)


def _tokenize(text: str) -> list[_Token]:
    tokens: list[_Token] = []
    pos = 0
    while pos < len(text):
        match = _TOKEN_RE.match(text, pos)
        if match is None:
            raise QuerySyntaxError(f"Unexpected character {text[pos]!r}", text, pos)
        kind, value = match.lastgroup, match.group()
        if kind == "number":
            tokens.append(_Token("NUMBER", value, pos))
        elif kind == "quoted":
            tokens.append(_Token("NAME", value[1:-1], pos))
        elif kind == "name":
            tokens.append(_Token("NAME", value, pos))
        elif kind == "op":
            tokens.append(_Token("OP", value, pos))
        pos = match.end()
    tokens.append(_Token("END", "", len(text)))
    return tokens


# ---------------------------------------------------------------------------
# Parser: one method per grammar rule
# ---------------------------------------------------------------------------


class _Parser:
    def __init__(self, text: str):
        self.text = text
        self.tokens = _tokenize(text)
        self.index = 0

    # -- token helpers -------------------------------------------------------

    @property
    def current(self) -> _Token:
        return self.tokens[self.index]

    def error(self, message: str, token: _Token | None = None) -> QuerySyntaxError:
        token = token or self.current
        return QuerySyntaxError(message, self.text, token.position)

    @staticmethod
    def describe(token: _Token) -> str:
        return "end of input" if token.kind == "END" else repr(token.value)

    def at_op(self, *values: str) -> bool:
        return self.current.kind == "OP" and self.current.value in values

    def advance(self) -> _Token:
        token = self.current
        self.index += 1
        return token

    def expect_op(self, value: str) -> _Token:
        if not self.at_op(value):
            raise self.error(f"Expected {value!r}, found {self.describe(self.current)}")
        return self.advance()

    def expect_name(self) -> str:
        if self.current.kind != "NAME":
            raise self.error(f"Expected a variable name, found {self.describe(self.current)}")
        return self.advance().value

    def expect_value(self) -> int:
        token = self.current
        if token.kind != "NUMBER" or not token.value.isdigit():
            raise self.error(
                f"Expected a value (a non-negative integer), found {self.describe(token)}"
            )
        self.advance()
        return int(token.value)

    def expect_end(self, hint: str = "") -> None:
        if self.current.kind != "END":
            raise self.error(f"Unexpected {self.describe(self.current)}{hint}")

    def has_comparison(self) -> bool:
        return any(t.kind == "OP" and t.value in (">=", "<=") for t in self.tokens)

    # -- grammar rules -------------------------------------------------------

    def expression(self) -> list[tuple[float, Query]]:
        terms: list[tuple[float, Query]] = []
        evidence_of_first: frozenset[tuple[str, int]] | None = None
        sign = 1.0
        if self.at_op("+", "-"):
            sign = -1.0 if self.advance().value == "-" else 1.0
        while True:
            start = self.current
            weight, query = self.term()
            if evidence_of_first is None:
                evidence_of_first = query.evidence_key
            elif query.evidence_key != evidence_of_first:
                raise self.error(
                    "All queries in an expression must have the same evidence", start
                )
            terms.append((sign * weight, query))
            if not self.at_op("+", "-"):
                return terms
            sign = -1.0 if self.advance().value == "-" else 1.0

    def term(self) -> tuple[float, Query]:
        weight = 1.0
        if self.current.kind == "NUMBER":
            weight = float(self.advance().value)
            if self.at_op("*"):
                self.advance()
        return weight, self.query()

    def query(self) -> Query:
        token = self.current
        if token.kind != "NAME" or token.value != "P":
            raise self.error(f"Expected a query 'P(...)', found {self.describe(token)}")
        self.advance()
        self.expect_op("(")
        atoms = [self.atom()]
        while self.at_op(","):
            self.advance()
            atoms.append(self.atom())
        evidence: list[Atom] = []
        if self.at_op("|"):
            self.advance()
            while True:
                name_token = self.current
                name = self.expect_name()
                if any(e.variable == name for e in evidence):
                    raise self.error(f"Evidence on {name!r} given twice", name_token)
                self.expect_op("=")
                evidence.append(Atom(name, self.expect_value()))
                if not self.at_op(","):
                    break
                self.advance()
        self.expect_op(")")
        return Query(tuple(atoms), tuple(evidence))

    def atom(self) -> Atom:
        variable = self.expect_name()
        subscript = self.subscript(nested_error=None) if self.at_op("_") else ()
        self.expect_op("=")
        return Atom(variable, self.expect_value(), subscript)

    def subscript(self, nested_error: str | None) -> tuple[Assignment, ...]:
        """Parse `_{...}`. Nesting is allowed when `nested_error` is None, else it is the error."""
        self.expect_op("_")
        self.expect_op("{")
        assignments: list[Assignment] = []
        while True:
            name_token = self.current
            name = self.expect_name()
            if any(a.variable == name for a in assignments):
                raise self.error(f"Intervention on {name!r} given twice", name_token)
            if self.at_op("_"):
                if nested_error is not None:
                    raise self.error(nested_error)
                inner = self.subscript(
                    nested_error="Only one level of nested interventions is supported"
                )
                assignments.append(Assignment(name, Potential(name, inner)))
            else:
                self.expect_op("=")
                assignments.append(Assignment(name, self.expect_value()))
            if not self.at_op(","):
                break
            self.advance()
        self.expect_op("}")
        return tuple(assignments)

    def monotonicity(self) -> Monotonicity:
        nested_error = "Monotonicity constraints cannot use nested interventions"
        left_token = self.current
        left_var = self.expect_name()
        left = self.subscript(nested_error)
        if not self.at_op(">=", "<="):
            raise self.error(f"Expected '>=' or '<=', found {self.describe(self.current)}")
        operator = self.advance().value
        right_token = self.current
        right_var = self.expect_name()
        right = self.subscript(nested_error)
        if left_var != right_var:
            raise self.error(
                "Both sides must refer to the same variable, "
                f"found {left_var!r} and {right_var!r}",
                right_token,
            )
        if set(left) == set(right):
            raise self.error("Both sides have the same interventions", left_token)
        upper, lower = (left, right) if operator == ">=" else (right, left)
        return Monotonicity(left_var, upper=upper, lower=lower)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def parse_query(text: str) -> Query:
    """Parse a single query, e.g. "P(Y_{X=1}=1 | X=0)".

    Raises:
        QuerySyntaxError: If the text is not valid, or is not a single unweighted query.
    """
    parser = _Parser(text)
    query = parser.query()
    parser.expect_end(": use parse_expression for linear combinations of queries")
    return query


def parse_expression(text: str) -> Expression:
    """Parse a linear combination of queries, e.g. "P(Y_{X=1}=1) - 0.5 * P(Y_{X=0}=1)".

    Weights of repeated queries are added; queries whose weights cancel are dropped.

    Raises:
        QuerySyntaxError: If the text is not valid, or the queries have different evidence.
    """
    parser = _Parser(text)
    terms = parser.expression()
    parser.expect_end()
    return Expression(tuple(terms))


def parse_monotonicity(text: str) -> Monotonicity:
    """Parse a monotonicity constraint, e.g. "Y_{X=1} >= Y_{X=0}".

    Raises:
        QuerySyntaxError: If the text is not valid.
    """
    parser = _Parser(text)
    constraint = parser.monotonicity()
    parser.expect_end()
    return constraint


def parse(text: str) -> Node:
    """Parse any construct of the language.

    Returns:
        A `Monotonicity` for text containing ">=" or "<=". Otherwise a `Query` if the text is a
        single query with weight 1, else an `Expression`.

    Raises:
        QuerySyntaxError: If the text is not valid.
    """
    parser = _Parser(text)
    if parser.has_comparison():
        return parse_monotonicity(text)
    terms = parser.expression()
    parser.expect_end()
    expression = Expression(tuple(terms))
    if len(expression.terms) == 1 and len(terms) == 1 and expression.terms[0][0] == 1.0:
        return expression.terms[0][1]
    return expression
