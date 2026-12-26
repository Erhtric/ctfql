"""Tokenizer and recursive-descent parser for the query language.

Grammar (whitespace is ignored)::

    expression     := "0" | ["+" | "-"] term (("+" | "-") term)*
    term           := [weight ["*"]] query
    weight         := NUMBER ["/" NUMBER]
    query          := "P" "(" atom ("," atom)* ["|" condition ("," condition)*] ")"
    condition      := atom | do
    do             := "do" "(" NAME "=" value ("," NAME "=" value)* ")"
    atom           := NAME [subscript] "=" value
    subscript      := "_" "{" intervention ("," intervention)* "}"
    intervention   := NAME "=" value | NAME flat_subscript    (the second form is nested)
    flat_subscript := "_" "{" NAME "=" value ("," NAME "=" value)* "}"
    value          := INT | SYMBOL

NAME is a letter followed by letters and digits, or any text without backticks written between
backticks (`my_var`). "_" starts a subscript, so it cannot be part of a bare name. A SYMBOL is
written like a NAME but may end in primes (x, x', y0''). INT is a non-negative integer; NUMBER
(a weight) may also be a decimal or use an exponent. "0" alone is the empty expression.

do(...) is shorthand: its assignments become the subscript of every atom of the query, evidence
included, so P(Y=1 | do(X=1), Z=0) is P(Y_{X=1}=1 | Z_{X=1}=0). A bare "do" is a keyword only when
"(" follows it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

from .ast import Assignment, Atom, Expression, Intervention, Nested, Node, Query, Value
from .errors import QuerySyntaxError

__all__ = ["parse", "parse_query", "parse_expression"]


# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Token:
    kind: str  # NAME, NUMBER, OP or END
    value: str
    position: int
    quoted: bool = False


_TOKEN_RE = re.compile(
    r"""
    (?P<space>\s+)
    | (?P<number>\d+(?:\.\d*)?(?:[eE][+-]?\d+)? | \.\d+(?:[eE][+-]?\d+)?)
    | (?P<quoted>`[^`]+`)
    | (?P<name>[A-Za-z][A-Za-z0-9]*'*)
    | (?P<op>[_{}(),|=+\-*/])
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
            tokens.append(_Token("NAME", value[1:-1], pos, quoted=True))
        elif kind == "name":
            tokens.append(_Token("NAME", value, pos))
        elif kind == "op":
            tokens.append(_Token("OP", value, pos))
        pos = match.end()
    tokens.append(_Token("END", "", len(text)))
    return tokens


# ---------------------------------------------------------------------------
# Parser: explicit methods for the grammar (1 method 1 rule)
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

    def peek(self) -> _Token:
        return self.tokens[min(self.index + 1, len(self.tokens) - 1)]

    def error(self, message: str, token: _Token | None = None) -> QuerySyntaxError:
        token = token or self.current
        return QuerySyntaxError(message, self.text, token.position)

    @staticmethod
    def describe(token: _Token) -> str:
        return "end of input" if token.kind == "END" else repr(token.value)

    def at_op(self, *values: str) -> bool:
        return self.current.kind == "OP" and self.current.value in values

    def at_do(self) -> bool:
        token, following = self.current, self.peek()
        return (
            token.kind == "NAME"
            and token.value == "do"
            and not token.quoted
            and following.kind == "OP"
            and following.value == "("
        )

    def advance(self) -> _Token:
        token = self.current
        self.index += 1
        return token

    def expect_op(self, value: str) -> _Token:
        if not self.at_op(value):
            raise self.error(f"Expected {value!r}, found {self.describe(self.current)}")
        return self.advance()

    def expect_name(self) -> str:
        token = self.current
        if token.kind != "NAME":
            raise self.error(f"Expected a variable name, found {self.describe(token)}")
        if not token.quoted and "'" in token.value:
            raise self.error(
                f"Primes are only allowed in symbolic values, not in the name {token.value!r}"
            )
        return self.advance().value

    def expect_value(self) -> Value:
        token = self.current
        if token.kind == "NAME":
            return self.advance().value
        if token.kind != "NUMBER" or not token.value.isdigit():
            raise self.error(
                "Expected a value (a non-negative integer or a symbol), "
                f"found {self.describe(token)}"
            )
        self.advance()
        return int(token.value)

    def expect_number(self) -> Fraction:
        token = self.current
        if token.kind != "NUMBER":
            raise self.error(f"Expected a number, found {self.describe(token)}")
        self.advance()
        return Fraction(token.value)

    def expect_end(self, hint: str = "") -> None:
        if self.current.kind != "END":
            raise self.error(f"Unexpected {self.describe(self.current)}{hint}")

    # -- grammar rules -------------------------------------------------------

    def expression(self) -> list[tuple[Fraction, Query]]:
        if self.current.kind == "NUMBER" and self.peek().kind == "END":
            token = self.current
            if self.expect_number() != 0:
                raise self.error("A constant expression can only be 0", token)
            return []
        terms: list[tuple[Fraction, Query]] = []
        sign = 1
        if self.at_op("+", "-"):
            sign = -1 if self.advance().value == "-" else 1
        while True:
            weight, query = self.term()
            terms.append((sign * weight, query))
            if not self.at_op("+", "-"):
                return terms
            sign = -1 if self.advance().value == "-" else 1

    def term(self) -> tuple[Fraction, Query]:
        weight = Fraction(1)
        if self.current.kind == "NUMBER":
            weight = self.expect_number()
            if self.at_op("/"):
                self.advance()
                token = self.current
                denominator = self.expect_number()
                if denominator == 0:
                    raise self.error("Division by zero", token)
                weight /= denominator
            if self.at_op("*"):
                self.advance()
        return weight, self.query()

    def query(self) -> Query:
        token = self.current
        if token.kind != "NAME" or token.value != "P":
            raise self.error(f"Expected a query 'P(...)', found {self.describe(token)}")
        self.advance()
        self.expect_op("(")
        starts = [self.current]  # the first token of every atom, then of every evidence atom
        atoms = [self.atom()]
        while self.at_op(","):
            self.advance()
            starts.append(self.current)
            atoms.append(self.atom())
        evidence: list[Atom] = []
        done: list[Intervention] = []  # the assignments of every do(...)
        if self.at_op("|"):
            self.advance()
            while True:
                if self.at_do():
                    self.do(done)
                else:
                    start = self.current
                    atom = self.atom()
                    target = (atom.variable, atom.subscript)
                    if any((e.variable, e.subscript) == target for e in evidence):
                        raise self.error(f"Evidence on {atom.variable!r} given twice", start)
                    starts.append(start)
                    evidence.append(atom)
                if not self.at_op(","):
                    break
                self.advance()
        self.expect_op(")")
        if done:
            for atom, start in zip(atoms + evidence, starts, strict=True):
                if atom.subscript:
                    raise self.error(
                        "do(...) cannot be combined with subscripts: "
                        "write the interventions as subscripts, e.g. Y_{X=1}",
                        start,
                    )
            atoms = [Atom(a.variable, a.value, tuple(done)) for a in atoms]
            evidence = [Atom(e.variable, e.value, tuple(done)) for e in evidence]
        return Query(tuple(atoms), tuple(evidence))

    def do(self, assignments: list[Intervention]) -> None:
        """Parse `do(...)` and append its assignments to `assignments`."""
        self.advance()
        self.expect_op("(")
        self.interventions(assignments, "do(...) only accepts assignments such as X=1")
        self.expect_op(")")

    def atom(self) -> Atom:
        if self.at_do():
            raise self.error("do(...) is only allowed after '|'")
        variable = self.expect_name()
        subscript = self.subscript(nested_error=None) if self.at_op("_") else ()
        self.expect_op("=")
        return Atom(variable, self.expect_value(), subscript)

    def subscript(self, nested_error: str | None) -> tuple[Intervention, ...]:
        """Parse `_{...}`. Nesting is allowed when `nested_error` is None, else it is the error."""
        self.expect_op("_")
        self.expect_op("{")
        assignments: list[Intervention] = []
        self.interventions(assignments, nested_error)
        self.expect_op("}")
        return tuple(assignments)

    def interventions(self, assignments: list[Intervention], nested_error: str | None) -> None:
        """Parse a comma-separated list of interventions and append them to `assignments`."""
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
                assignments.append(Nested(name, inner))
            else:
                self.expect_op("=")
                assignments.append(Assignment(name, self.expect_value()))
            if not self.at_op(","):
                break
            self.advance()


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
    """Parse a linear combination of queries, e.g. "P(Y_{X=1}=1) - 1/2 * P(Y_{X=0}=1)".

    Weights are exact fractions. Weights of repeated queries are added and queries whose weights
    cancel are dropped. "0" is the empty expression.

    Raises:
        QuerySyntaxError: If the text is not valid.
    """
    parser = _Parser(text)
    terms = parser.expression()
    parser.expect_end()
    return Expression(tuple(terms))


def parse(text: str) -> Node:
    """Parse any construct of the language.

    Returns:
        A `Query` if the text is a single query with weight 1, else an `Expression`.

    Raises:
        QuerySyntaxError: If the text is not valid.
    """
    parser = _Parser(text)
    terms = parser.expression()
    parser.expect_end()
    expression = Expression(tuple(terms))
    if len(expression.terms) == 1 and len(terms) == 1 and expression.terms[0][0] == 1:
        return expression.terms[0][1]
    return expression
