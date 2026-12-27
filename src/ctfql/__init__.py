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

from .adapter import Adapter
from .ast import (
    And,
    Assignment,
    Atom,
    Category,
    Comparison,
    Expression,
    Factor,
    Formula,
    Intervention,
    Nested,
    Node,
    Not,
    Or,
    PotentialOutcome,
    Product,
    Query,
    Ratio,
    Sum,
    Term,
    Value,
)
from .builder import P, Variable, sum_over, variables
from .errors import QuerySyntaxError, UnknownVariableError, UnsupportedError
from .formatter import format, tree
from .parser import parse, parse_expression, parse_query
from .tex import to_latex

__version__ = "0.6.6"

__all__ = [
    "Adapter",
    "And",
    "Assignment",
    "Atom",
    "Category",
    "Comparison",
    "Expression",
    "Factor",
    "Formula",
    "Node",
    "Intervention",
    "Nested",
    "Not",
    "Or",
    "P",
    "PotentialOutcome",
    "Product",
    "Query",
    "QuerySyntaxError",
    "Ratio",
    "Sum",
    "Term",
    "UnknownVariableError",
    "UnsupportedError",
    "Value",
    "Variable",
    "format",
    "parse",
    "parse_expression",
    "parse_query",
    "sum_over",
    "to_latex",
    "tree",
    "variables",
    "__version__",
]
