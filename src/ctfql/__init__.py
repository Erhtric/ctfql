"""ctfql: a small text language for counterfactual queries.

Write queries in the usual notation, parse them into a neutral syntax tree, and write them back::

    >>> import ctfql
    >>> q = ctfql.parse("P(Y_{X=1}=1 | X=0, Y=0)")
    >>> q.atoms[0]
    Atom(variable='Y', value=1, subscript=(Assignment(variable='X', value=1),))
    >>> ctfql.format(q)
    'P(Y_{X=1}=1 | X=0, Y=0)'

The syntax tree (`ctfql.ast`) holds only strings, numbers and tuples, so any library can
convert it into its own objects with a small adapter.
"""

from .ast import Assignment, Atom, Expression, Monotonicity, Node, Potential, Query
from .errors import QuerySyntaxError
from .formatter import format
from .parser import parse, parse_expression, parse_monotonicity, parse_query

__version__ = "0.1.0"

__all__ = [
    "Assignment",
    "Atom",
    "Expression",
    "Monotonicity",
    "Node",
    "Potential",
    "Query",
    "QuerySyntaxError",
    "format",
    "parse",
    "parse_expression",
    "parse_monotonicity",
    "parse_query",
    "__version__",
]
