"""ctfql: a small text language for counterfactual queries.

Write queries in the usual notation, parse them into a neutral syntax tree, and write them back::

    >>> import ctfql
    >>> q = ctfql.parse("P(Y_{X=1}=1 | X=0, Y=0)")
    >>> q.atoms[0]
    Atom(variable='Y', value=1, subscript=(Assignment(variable='X', value=1),))
    >>> ctfql.format(q)
    'P(Y_{X=1}=1 | X=0, Y=0)'

The syntax tree (`ctfql.ast`) holds only strings, integers, fractions and tuples, so any library can
convert it into its own objects with a small adapter.
"""

from .ast import Assignment, Atom, Expression, Intervention, Nested, Node, Query, Value
from .errors import QuerySyntaxError
from .formatter import format
from .parser import parse, parse_expression, parse_query

__version__ = "0.3.1"

__all__ = [
    "Assignment",
    "Atom",
    "Expression",
    "Node",
    "Intervention",
    "Nested",
    "Query",
    "QuerySyntaxError",
    "Value",
    "format",
    "parse",
    "parse_expression",
    "parse_query",
    "__version__",
]
