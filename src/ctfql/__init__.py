"""ctfql: a small text language for counterfactual queries.

Write queries in the usual notation, parse them into a neutral syntax tree, and write them back::

    >>> import ctfql
    >>> q = ctfql.parse("P(Y_{X=1}=1 | X=0, Y=0)")
    >>> q.atoms[0]
    Atom(variable='Y', value=1, subscript=(Assignment(variable='X', value=1),))
    >>> ctfql.format(q)
    'P(Y_{X=1}=1 | X=0, Y=0)'

The syntax tree (`ctfql.ast`) holds only strings, integers, fractions and tuples, so any library can
convert it into its own objects with a small adapter. `ctfql.builder` makes the same nodes from
Python objects::

    >>> X, Y = ctfql.variables("X", "Y")
    >>> ctfql.P(Y.subscript(X.equals(1)).equals(1), given=(X.equals(0), Y.equals(0))) == q
    True
"""

from .ast import (
    And,
    Assignment,
    Atom,
    Expression,
    Formula,
    Intervention,
    Nested,
    Node,
    Not,
    Or,
    Query,
    Value,
)
from .builder import P, PotentialOutcome, Variable, variables
from .errors import QuerySyntaxError
from .formatter import format, tree
from .parser import parse, parse_expression, parse_query

__version__ = "0.5.1"

__all__ = [
    "And",
    "Assignment",
    "Atom",
    "Expression",
    "Formula",
    "Node",
    "Intervention",
    "Nested",
    "Not",
    "Or",
    "P",
    "PotentialOutcome",
    "Query",
    "QuerySyntaxError",
    "Value",
    "Variable",
    "format",
    "parse",
    "parse_expression",
    "parse_query",
    "tree",
    "variables",
    "__version__",
]
