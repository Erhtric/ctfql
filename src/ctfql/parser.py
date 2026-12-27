"""Tokenizer and recursive-descent parser for the query language.

Grammar (whitespace is ignored)::

    expression     := ["+" | "-"] term (("+" | "-") term)*
    term           := weight | [weight ["*"]] factor (("*" | "/") factor)*
    weight         := NUMBER (("*" | "/") NUMBER)*
    factor         := NUMBER | query | sum | "(" expression ")"
    sum            := "sum" "_" "{" NAME "=" SYMBOL ("," NAME "=" SYMBOL)* "}" term
    query          := "P" ["_" "{" NAME "}"] "(" entry ("," entry)* [evidence] ")"
    evidence       := "|" condition ("," condition)*
    condition      := entry | do
    entry          := formula | NAME [subscript]    (the second form is a free variable)
    formula        := conjunct ("or" conjunct)*
    conjunct       := literal ("and" literal)*
    literal        := "not" literal | "(" formula ")" | atom
    do             := "do" "(" NAME "=" value ("," NAME "=" value)* ")"
    atom           := NAME [subscript] operator (value | NAME subscript)
    operator       := "=" | "!=" | "<" | "<=" | ">" | ">="
    subscript      := "_" "{" [intervention ("," intervention)*] "}"
    intervention   := NAME "=" value | NAME flat_subscript    (the second form is nested)
    flat_subscript := "_" "{" NAME "=" value ("," NAME "=" value)* "}"
    value          := INT | SYMBOL | CATEGORY

NAME is a letter followed by letters and digits, or any text without backticks written between
backticks (`my_var`). "_" starts a subscript, so it cannot be part of a bare name. A SYMBOL is
written like a NAME but may end in primes (x, x', y0''). INT is a non-negative integer; NUMBER
(a weight) may also be a decimal or use an exponent. "0" is the empty expression. A CATEGORY is any
text without double quotes, written between double quotes ("low").

On the right of an operator a bare name is a symbol, and a name with a subscript is a variable: the
variable Y without interventions is written Y_{}. "Y!=0" is read as "not Y=0".

"*" and "/" group from the left. A sum covers the rest of its term, up to the next "+", "-" or ")".
The name in P_{trial}(...) says which distribution the probability comes from. "P" and "sum" are
special only at the start of a factor, so variables can have those names.

"not" binds tighter than "and", "and" tighter than "or", and the comma, which also means "and", is
the loosest. The three words are still usable as names: "and" and "or" are operators only after a
complete formula, and "not" is a name when an operator or "_" follows it.

do(...) is shorthand: its assignments become the subscript of every atom of the query, evidence
included, so P(Y=1 | do(X=1), Z=0) is P(Y_{X=1}=1 | Z_{X=1}=0). A bare "do" is a keyword only when
"(" follows it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from fractions import Fraction

from .ast import (
    And,
    Assignment,
    Atom,
    Category,
    Comparison,
    Expression,
    Formula,
    Intervention,
    Nested,
    Node,
    Not,
    Or,
    PotentialOutcome,
    Query,
    Term,
    Value,
    _constant,
    _divide,
    _multiply,
    _sum,
    _target,
)
from .errors import QuerySyntaxError

__all__ = ["parse", "parse_query", "parse_expression"]

# Bounds that keep hostile input cheap: a number may have at most this many digits once its
# exponent is written out, and formulas may be nested at most this deep.
_MAX_DIGITS = 4000
_MAX_DEPTH = 100

_OPERATORS = ("=", "!=", "<", "<=", ">", ">=")


# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Token:
    kind: str  # NAME, NUMBER, CATEGORY, OP or END
    value: str
    position: int
    quoted: bool = False


_TOKEN_RE = re.compile(
    r"""
    (?P<space>\s+)
    | (?P<number>[0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)? | \.[0-9]+(?:[eE][+-]?[0-9]+)?)
    | (?P<quoted>`[^`]+`)
    | (?P<category>"[^"]+")
    | (?P<name>[A-Za-z][A-Za-z0-9]*'*)
    | (?P<op>[!<>]= | [_{}(),|=+\-*/<>])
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
        elif kind == "category":
            tokens.append(_Token("CATEGORY", value[1:-1], pos))
        elif kind == "name":
            tokens.append(_Token("NAME", value, pos))
        elif kind == "op":
            tokens.append(_Token("OP", value, pos))
        pos = match.end()
    tokens.append(_Token("END", "", len(text)))
    return tokens


def _intervene(
    formula: Formula | PotentialOutcome, subscript: tuple[Intervention, ...]
) -> Formula | PotentialOutcome:
    """Give every atom of a formula the same subscript."""
    if isinstance(formula, PotentialOutcome):
        return PotentialOutcome(formula.variable, subscript)
    if isinstance(formula, Atom):
        return Atom(formula.variable, formula.value, subscript)
    if isinstance(formula, Comparison):  # with a value: do(...) is rejected next to subscripts
        outcome = PotentialOutcome(formula.left.variable, subscript)
        return Comparison(outcome, formula.operator, formula.right)
    if isinstance(formula, Not):
        return Not(_intervene(formula.operand, subscript))
    return type(formula)(tuple(_intervene(f, subscript) for f in formula.operands))


# ---------------------------------------------------------------------------
# Parser: explicit methods for the grammar (1 method 1 rule)
# ---------------------------------------------------------------------------
class _Parser:
    def __init__(self, text: str):
        self.text = text
        self.tokens = _tokenize(text)
        self.index = 0
        # Atoms, comparisons and free variables of the current query, with their start and whether
        # they have a subscript, which may be the empty one.
        self.atoms: list[tuple[Atom | Comparison | PotentialOutcome, _Token, bool]] = []
        self.depth = 0  # how deeply the formula being read is nested
        self.height = 0  # how many levels the last factor or term contains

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

    def at_word(self, word: str) -> bool:
        token = self.current
        return token.kind == "NAME" and token.value == word and not token.quoted

    def at_not(self) -> bool:
        following = self.peek()
        is_name = following.kind == "OP" and following.value in ("_", *_OPERATORS)
        return self.at_word("not") and not is_name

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
        if token.kind == "CATEGORY":
            return Category(self.advance().value)
        if token.kind != "NUMBER" or not token.value.isdigit():
            raise self.error(
                "Expected a value (a non-negative integer, a symbol or a word in double quotes), "
                f"found {self.describe(token)}"
            )
        self.check_size(token)
        self.advance()
        return int(token.value)

    def check_size(self, token: _Token) -> None:
        """Reject numbers that are too large to handle cheaply."""
        mantissa, _, exponent = token.value.lower().partition("e")
        exponent = exponent.lstrip("+-").lstrip("0")  # 1e00001 is 1e1
        too_long = len(exponent) > len(str(_MAX_DIGITS))  # also avoids int() on a huge string
        if too_long or len(mantissa) + (int(exponent) if exponent else 0) > _MAX_DIGITS:
            raise self.error(f"Number too large (more than {_MAX_DIGITS} digits)", token)

    def expect_number(self) -> Fraction:
        token = self.current
        if token.kind != "NUMBER":
            raise self.error(f"Expected a number, found {self.describe(token)}")
        self.check_size(token)
        self.advance()
        return Fraction(token.value)

    def expect_end(self, hint: str = "") -> None:
        if self.current.kind != "END":
            raise self.error(f"Unexpected {self.describe(self.current)}{hint}")

    @contextmanager
    def nested(self) -> Iterator[None]:
        """Count one level of nesting, and reject text that is nested too deeply."""
        if self.depth >= _MAX_DEPTH:
            raise self.error(f"Formula nested more than {_MAX_DEPTH} levels deep")
        self.depth += 1
        try:
            yield
        finally:
            self.depth -= 1

    # -- grammar rules -------------------------------------------------------

    def expression(self) -> tuple[Expression, int]:
        """Parse an expression. Also return how many terms it was written with."""
        terms: list[tuple[Fraction, Term]] = []
        count, sign, height = 0, 1, 0
        if self.at_op("+", "-"):
            sign = -1 if self.advance().value == "-" else 1
        while True:
            terms += [(sign * weight, term) for weight, term in self.term().terms]
            count += 1
            height = max(height, self.height)
            if not self.at_op("+", "-"):
                self.height = height
                return Expression(tuple(terms)), count
            sign = -1 if self.advance().value == "-" else 1

    def term(self) -> Expression:
        only_numbers = self.current.kind == "NUMBER"
        factors = [self.factor()]  # multiplied together at once, which sorts them only once
        height = self.height
        while True:
            if self.at_op("*"):
                self.advance()
            elif self.at_op("/"):
                self.advance()
                start = self.current
                divisor = self.factor()
                # Dividing repeatedly nests as well: a / b / c is a ratio inside a ratio.
                height = max(height, self.height) + 1
                if height > _MAX_DEPTH:
                    raise self.error(f"Formula nested more than {_MAX_DEPTH} levels deep", start)
                only_numbers = only_numbers and start.kind == "NUMBER"
                if not divisor.terms:
                    raise self.error("Division by zero", start)
                factors = [_divide(_multiply(factors), divisor)]
                continue
            elif not only_numbers or not (self.current.kind == "NAME" or self.at_op("(")):
                self.height = height
                return _multiply(factors)  # "*" is optional only after a leading weight
            only_numbers = only_numbers and self.current.kind == "NUMBER"
            factors.append(self.factor())
            height = max(height, self.height)

    def factor(self) -> Expression:
        if self.current.kind == "NUMBER":
            self.height = 0
            return _constant(self.expect_number())
        if self.at_word("sum"):
            return self.sum()
        if self.at_op("("):
            with self.nested():
                self.advance()
                expression, _ = self.expression()
                self.expect_op(")")
                self.height += 1
                return expression
        self.height = 0
        return Expression(((1, self.query()),))

    def sum(self) -> Expression:
        with self.nested():
            self.advance()
            self.expect_op("_")
            self.expect_op("{")
            bindings: list[Assignment] = []
            while True:
                variable = self.expect_name()
                self.expect_op("=")
                token = self.current
                if token.kind != "NAME":
                    raise self.error(
                        "Expected a symbol to sum over, such as m in sum_{M=m}, "
                        f"found {self.describe(token)}"
                    )
                if any(b.value == token.value for b in bindings):
                    raise self.error(f"Symbol {token.value!r} given twice in the sum")
                bindings.append(Assignment(variable, self.advance().value))
                if not self.at_op(","):
                    break
                self.advance()
            self.expect_op("}")
            body = self.term()
            self.height += 1
            return _sum(tuple(bindings), body)

    def query(self) -> Query:
        token = self.current
        if token.kind != "NAME" or token.value != "P":
            raise self.error(f"Expected a query 'P(...)', found {self.describe(token)}")
        self.advance()
        source = None
        if self.at_op("_"):
            self.advance()
            self.expect_op("{")
            source = self.expect_name()
            self.expect_op("}")
        self.expect_op("(")
        self.atoms = []
        event = [self.entry()]
        while self.at_op(","):
            self.advance()
            event.append(self.entry())
        evidence: list[Formula | PotentialOutcome] = []
        targets: set[tuple[str, tuple[Intervention, ...]]] = set()
        done: list[Intervention] = []  # the assignments of every do(...)
        if self.at_op("|"):
            self.advance()
            while True:
                if self.at_do():
                    self.do(done)
                else:
                    first = len(self.atoms)
                    formula = self.entry()
                    evidence.append(formula)
                    # Only plain atoms must be unique: "X=0 or X=1" is valid evidence.
                    parts = formula.operands if isinstance(formula, And) else (formula,)
                    plain = {id(f) for f in parts}
                    for atom, start, _ in self.atoms[first:]:
                        if id(atom) not in plain:
                            continue
                        target = _target(atom)
                        if target is None:
                            continue
                        if target in targets:
                            raise self.error(f"Evidence on {atom.variable!r} given twice", start)
                        targets.add(target)
                if not self.at_op(","):
                    break
                self.advance()
        self.expect_op(")")
        if done:
            for _, start, has_subscript in self.atoms:
                if has_subscript:
                    raise self.error(
                        "do(...) cannot be combined with subscripts: "
                        "write the interventions as subscripts, e.g. Y_{X=1}",
                        start,
                    )
            event = [_intervene(f, tuple(done)) for f in event]
            evidence = [_intervene(f, tuple(done)) for f in evidence]
        return Query(tuple(event), tuple(evidence), source)

    def entry(self) -> Formula | PotentialOutcome:
        """Parse a formula or a free variable: a name with nothing to compare it with."""
        start, index = self.current, self.index
        if start.kind == "NAME" and not self.at_not():
            variable = self.expect_name()
            has_subscript = self.at_op("_")
            subscript = self.outcome_subscript() if has_subscript else ()
            if self.at_op(",", "|", ")"):
                outcome = PotentialOutcome(variable, subscript)
                self.atoms.append((outcome, start, has_subscript))
                return outcome
            self.index = index
        return self.formula()

    def formula(self) -> Formula:
        operands = [self.conjunct()]
        while self.at_word("or"):
            self.advance()
            operands.append(self.conjunct())
        return Or(tuple(operands)) if len(operands) > 1 else operands[0]

    def conjunct(self) -> Formula:
        operands = [self.literal()]
        while self.at_word("and"):
            self.advance()
            operands.append(self.literal())
        return And(tuple(operands)) if len(operands) > 1 else operands[0]

    def literal(self) -> Formula:
        if not (self.at_not() or self.at_op("(")):
            return self.atom()
        with self.nested():
            if self.at_not():
                self.advance()
                return Not(self.literal())
            self.advance()
            formula = self.formula()
            self.expect_op(")")
            return formula

    def do(self, assignments: list[Intervention]) -> None:
        """Parse `do(...)` and append its assignments to `assignments`."""
        self.advance()
        self.expect_op("(")
        self.interventions(assignments, "do(...) only accepts assignments such as X=1")
        self.expect_op(")")

    def atom(self) -> Formula:
        if self.at_do():
            raise self.error("do(...) is only allowed after '|', as a separate condition")
        start = self.current
        variable = self.expect_name()
        has_subscript = self.at_op("_")
        subscript = self.outcome_subscript() if has_subscript else ()
        if not self.at_op(*_OPERATORS):
            self.expect_op("=")
        operator = self.advance().value
        negated = operator == "!="
        if negated:
            operator = "="
        following = self.peek()
        if self.current.kind == "NAME" and following.kind == "OP" and following.value == "_":
            right = PotentialOutcome(self.expect_name(), self.outcome_subscript())
            atom = Comparison(PotentialOutcome(variable, subscript), operator, right)
            has_subscript = True
        elif operator == "=":
            atom = Atom(variable, self.expect_value(), subscript)
        else:
            atom = Comparison(PotentialOutcome(variable, subscript), operator, self.expect_value())
        self.atoms.append((atom, start, has_subscript))
        return Not(atom) if negated else atom

    def outcome_subscript(self) -> tuple[Intervention, ...]:
        """Parse the subscript of an outcome, which may be the empty `_{}`."""
        if self.peek().value == "{" and self.tokens[self.index + 2].value == "}":
            self.index += 3
            return ()
        return self.subscript(nested_error=None)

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
    """Parse an expression, e.g. "P(Y_{X=1}=1) - 1/2 * P(Y_{X=0}=1)".

    Besides linear combinations, this covers products, quotients and sums over the values of a
    variable, e.g. "sum_{Z=z} P(Y=1 | X=1, Z=z) * P(Z=z)".

    Weights are exact fractions. Weights of repeated terms are added and terms whose weights
    cancel are dropped. "0" is the empty expression.

    Raises:
        QuerySyntaxError: If the text is not valid.
    """
    parser = _Parser(text)
    expression, _ = parser.expression()
    parser.expect_end()
    return expression


def parse(text: str) -> Node:
    """Parse any construct of the language.

    Returns:
        A `Query` if the text is a single query with weight 1, else an `Expression`.

    Raises:
        QuerySyntaxError: If the text is not valid.
    """
    parser = _Parser(text)
    expression, count = parser.expression()
    parser.expect_end()
    if count == 1 and len(expression.terms) == 1:
        weight, term = expression.terms[0]
        if weight == 1 and isinstance(term, Query):
            return term
    return expression
