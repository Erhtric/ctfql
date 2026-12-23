# ctfql: a counterfactual query language

`ctfql` lets you write causal and counterfactual queries as combinations of potential outcomes. For the potential-outcomes framework see [Rubin (1974)](https://doi.org/10.1037/h0037350). For the hierarchy of observational, interventional and counterfactual queries see [Shpitser and Pearl (2008)](https://jmlr.org/papers/v9/shpitser08a.html) and [Bareinboim et al. (2022)](https://doi.org/10.1145/3501714.3501743).

The package pipeline is pretty straightforward: a parser generates a small, neutral syntax tree. It is important to understand that the library deals only with the syntax (or structure) of a query involving random variables or potential outcomes. As such the actual semantics, e.g., whether the variable ranges over a binary domain or it is well defined withing a causal model it is responsibility of the downstream library.

An example:
```python
>>> import ctfql
>>> q = ctfql.parse("P(Y_{X=1}=1, Y_{X=0}=0)")      # probability of necessity and sufficiency
>>> q.atoms[1]
Atom(variable='Y', value=0, subscript=(Assignment(variable='X', value=0),))
>>> ctfql.format(q)
'P(Y_{X=1}=1, Y_{X=0}=0)'
```

## Dependencies

By design the library do not require any dependency. It runs on Python 3.10 or later. The syntax tree holds only strings, numbers and tuples, so any causal-inference library can use it through a small adapter; that is we assume that the final downstream task is properly translated by a custom adapter for which this library does not account for.

## Install

```bash
pip install "ctfql @ git+https://github.com/Erhtric/ctfql@v0.1.0"
# or, with uv
uv add "ctfql @ git+https://github.com/Erhtric/ctfql" --tag v0.1.0
```

## The language

| Text | Meaning | Parsed as |
|---|---|---|
| `P(Y=1)` | observational probability | `Query` |
| `P(Y_{X=1}=1, Y_{X=0}=0)` | joint counterfactual (PNS) | `Query` |
| `P(Y_{X=1}=1 \| X=0, Y=0)` | conditional; evidence after `\|` | `Query` |
| `P(Y_{X=1}=1) - P(Y_{X=0}=1)` | linear combination (ACE) | `Expression` |
| `0.5 * P(Y=1) + 2 P(Y=0)` | weights, with optional `*` | `Expression` |
| `P(Y_{X=1, M_{X=0}}=1)` | nested intervention: M set to M_{X=0} | `Query` |

`parse` returns a `Query` when the text is a single query with weight 1, and an `Expression` otherwise. `parse_query` and `parse_expression` each accept only their own construct.

ctfql describes queries only. Assumptions and constraints on a model, such as monotonicity, belong to the library that uses the query, and each library provides its own API for them.

Conventions:
- **Names** are a letter followed by letters and digits. `_` starts a subscript, so a name that contains it (or any other character) must be written in backticks, e.g. `` `my_var` ``.
- **Values** are non-negative integers. A variable with *d* values takes the values 0, …, *d*−1.
- **Weights** can be decimals or use an exponent (`1e-3`). Repeated queries in an expression have their weights added, and terms that cancel are dropped.
- **Evidence** must be the same in every term of an expression, so a conditional expression has a single denominator.
- **Nesting** is one level deep (`Y_{M_{X=0}}`, not `Y_{M_{W_{X=0}}}`).

### Grammar

```
expression     := ["+" | "-"] term (("+" | "-") term)*
term           := [NUMBER ["*"]] query
query          := "P" "(" atom ("," atom)* ["|" assignment ("," assignment)*] ")"
atom           := NAME [subscript] "=" INT
subscript      := "_" "{" intervention ("," intervention)* "}"
intervention   := NAME "=" INT | NAME flat_subscript
flat_subscript := "_" "{" NAME "=" INT ("," NAME "=" INT)* "}"
assignment     := NAME "=" INT
```

### Errors

Invalid text raises `ctfql.QuerySyntaxError`, a subclass of `ValueError`. Its message points at the offending character, and the error also carries `.text` and `.position`:

```
>>> ctfql.parse("P(Y_{X=1}=1 | X=0")
QuerySyntaxError: Expected ')', found end of input (at position 17)
  P(Y_{X=1}=1 | X=0
                   ^
```

## The syntax tree

All nodes are frozen, hashable dataclasses in `ctfql.ast`, and they validate themselves when constructed:

| Node | Fields | Example |
|---|---|---|
| `Assignment` | `variable: str`, `value: int \| Potential` | `X=1`, or `M=M_{X=1}` |
| `Potential` | `variable: str`, `subscript: tuple[Assignment, ...]` | `M_{X=1}` used as a value |
| `Atom` | `variable: str`, `value: int`, `subscript: tuple[Assignment, ...]` | `Y_{X=1}=1` |
| `Query` | `atoms: tuple[Atom, ...]`, `evidence: tuple[Atom, ...]` | `P(Y_{X=1}=1 \| X=0)` |
| `Expression` | `terms: tuple[tuple[float, Query], ...]` | `P(…) - 0.5 * P(…)` |

`ctfql.format(node)` writes any `Query` or `Expression` back as text, and `parse(format(node)) == node` always holds.

## Writing an adapter

To use `ctfql` in your library, convert its nodes into your own objects. A complete adapter fits in a few dozen lines:

```python
import ctfql

def to_mine(node):
    if isinstance(node, ctfql.Query):
        return MyQuery(
            [MyAtom(a.variable, a.value, interventions(a.subscript)) for a in node.atoms],
            evidence={e.variable: e.value for e in node.evidence},
        )
    if isinstance(node, ctfql.Expression):
        return sum(weight * to_mine(query) for weight, query in node.terms)
    ...

def interventions(subscript):
    return {
        a.variable: interventions(a.value.subscript) if isinstance(a.value, ctfql.Potential) else a.value
        for a in subscript
    }
```

## Idea and misc
The idea came from the need to write causal queries, in particular within Pearl's structural causal model framework ([Pearl, 2009](https://doi.org/10.1017/CBO9780511803161)). For now, it supports the following academic project, developed as part of a PhD program:
- [conservative-pid](https://github.com/Erhtric/copid), which bounds counterfactual queries by linear programming (`cpid/dsl.py`) under (minimal) assumptions which we argue they are implied by the queries themselves.

## Development

```bash
uv run pytest        # tests and doctests
uv run ruff check
```

## License

MIT
