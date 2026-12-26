# ctfql: a counterfactual query language

`ctfql` lets you write causal and counterfactual queries as combinations of potential outcomes. For the potential-outcomes framework see [Rubin (1974)](https://doi.org/10.1037/h0037350). For the hierarchy of observational, interventional and counterfactual queries see [Shpitser and Pearl (2008)](https://jmlr.org/papers/v9/shpitser08a.html) and [Bareinboim et al. (2022)](https://doi.org/10.1145/3501714.3501743).

The package pipeline is straightforward: a parser produces a small, neutral syntax tree. The library deals only with the syntax (the structure) of a query over random variables and potential outcomes. The semantics, e.g. whether a variable is binary or whether a query is well defined within a given causal model, are the responsibility of the downstream library.

An example:
```python
>>> import ctfql
>>> q = ctfql.parse("P(Y_{X=1}=1, Y_{X=0}=0)")      # probability of necessity and sufficiency
>>> q.atoms[0]                                      # atoms are kept in a canonical order
Atom(variable='Y', value=0, subscript=(Assignment(variable='X', value=0),))
>>> ctfql.format(q)
'P(Y_{X=0}=0, Y_{X=1}=1)'
```

## Dependencies

By design the library has no dependencies. It runs on Python 3.10 or later. The syntax tree holds only strings, integers, fractions and tuples, so any causal-inference library can use it through a small adapter of its own; translating a query into the downstream task is that adapter's job.

## Install

```bash
pip install "ctfql @ git+https://github.com/Erhtric/ctfql@v0.4.0"
# or, with uv
uv add "ctfql @ git+https://github.com/Erhtric/ctfql" --tag v0.4.0
```

## The language

| Text | Meaning | Parsed as |
|---|---|---|
| `P(Y=1)` | observational probability | `Query` |
| `P(Y_{X=1}=1, Y_{X=0}=0)` | joint counterfactual (PNS) | `Query` |
| `P(Y_{X=1}=1 \| X=0, Y=0)` | conditional; evidence after `\|` | `Query` |
| `P(Y_{X=1}=1 \| Y_{X=0}=0)` | counterfactual evidence | `Query` |
| `P(Y=1 \| do(X=1))` | interventional; same as `P(Y_{X=1}=1)` | `Query` |
| `P(Y_{X=x}=y \| X=x')` | symbolic values | `Query` |
| `P(Y_{X=1}=1) - P(Y_{X=0}=1)` | linear combination (ACE) | `Expression` |
| `P(Y=1 \| X=1) - P(Y=1 \| X=0)` | terms may have different evidence | `Expression` |
| `0.5 * P(Y=1) + 1/3 P(Y=0)` | exact weights, with optional `*` | `Expression` |
| `0` | the empty expression | `Expression` |
| `P(Y_{X=1, M_{X=0}}=1)` | nested intervention: M set to M_{X=0} | `Query` |

`parse` returns a `Query` when the text is a single query with weight 1, and an `Expression` otherwise. `parse_query` and `parse_expression` each accept only their own construct.

ctfql describes queries only. Assumptions and constraints on a model, such as monotonicity, belong to the library that uses the query, and each library provides its own API for them.

Conventions:
- **Names** are a letter followed by letters and digits. `_` starts a subscript, so a name that contains it (or any other character) must be written in backticks, e.g. `` `my_var` ``.
- **Values** are non-negative integers or symbols. A variable with *d* values takes the values 0, …, *d*−1. A symbol is written like a name and may end in primes (`x`, `x'`, `y0''`); other symbols go in backticks. What a symbol stands for is up to the consuming library.
- **Weights** are exact fractions. They can be integers, decimals, use an exponent (`1e-3`) or be a ratio (`1/3`). Repeated queries in an expression have their weights added, and terms that cancel are dropped; if every term cancels the result is the empty expression, written `0`.
- **Evidence** can be factual (`X=0`) or counterfactual (`Y_{X=0}=0`), and each term of an expression has its own. Restrictions such as a shared denominator belong to the consuming library.
- **`do(...)`** is shorthand for subscripts. It may appear anywhere after `|` and applies to every atom of the query, evidence included: `P(Y=1 | do(X=1), Z=0)` is `P(Y_{X=1}=1 | Z_{X=1}=0)`, not `P(Y_{X=1}=1 | Z=0)`. The tree holds only the subscripts, so both spellings are equal and `format` writes the subscript form. It accepts plain assignments only and cannot be combined with atoms that already have a subscript. A variable can still be named `do`.
- **Order** does not matter: subscripts, the atoms of a query and its evidence are sorted, so `P(Y=1, X=0)` and `P(X=0, Y=1)` are the same query. An expression keeps its terms in order of first appearance, but equality ignores that order.
- **Nesting** is one level deep (`Y_{M_{X=0}}`, not `Y_{M_{W_{X=0}}}`).

### Grammar

```
expression     := "0" | ["+" | "-"] term (("+" | "-") term)*
term           := [weight ["*"]] query
weight         := NUMBER ["/" NUMBER]
query          := "P" "(" atom ("," atom)* ["|" condition ("," condition)*] ")"
condition      := atom | do
do             := "do" "(" NAME "=" value ("," NAME "=" value)* ")"
atom           := NAME [subscript] "=" value
subscript      := "_" "{" intervention ("," intervention)* "}"
intervention   := NAME "=" value | NAME flat_subscript
flat_subscript := "_" "{" NAME "=" value ("," NAME "=" value)* "}"
value          := INT | SYMBOL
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

All nodes are frozen, hashable dataclasses in `ctfql.ast`, and they validate themselves when constructed. `Value` is `int | str`: an integer value or a symbol. `Intervention` is `Assignment | Nested`: a subscript entry either sets a variable to a value, or sets it to the value it would take under another (flat) intervention.

| Node | Fields | Example |
|---|---|---|
| `Assignment` | `variable: str`, `value: Value` | `X=1`, `X=x` |
| `Nested` | `variable: str`, `subscript: tuple[Assignment, ...]` | `M_{X=1}` in `Y_{M_{X=1}}` |
| `Atom` | `variable: str`, `value: Value`, `subscript: tuple[Intervention, ...]` | `Y_{X=1}=1` |
| `Query` | `atoms: tuple[Atom, ...]`, `evidence: tuple[Atom, ...]` | `P(Y_{X=1}=1 \| X=0)` |
| `Expression` | `terms: tuple[tuple[Fraction, Query], ...]` | `P(…) - 0.5 * P(…)` |

`Expression` accepts `int`, `float` and `Fraction` weights and stores them as `Fraction`; a float is read as the decimal it prints as, so `0.1` becomes `1/10`.

`ctfql.format(node)` writes any `Query` or `Expression` back as text, and `parse(format(node)) == node` always holds. Weights are written as exact decimals when they have one (`0.25`) and as ratios otherwise (`1/3`).

## Writing an adapter

To use `ctfql` in your library, convert its nodes into your own objects. A complete adapter fits in a few dozen lines:

```python
import ctfql

def to_mine(node):
    if isinstance(node, ctfql.Query):
        return MyQuery(
            [atom(a) for a in node.atoms],
            evidence=[atom(e) for e in node.evidence],
        )
    if isinstance(node, ctfql.Expression):
        return sum(weight * to_mine(query) for weight, query in node.terms)
    ...

def atom(a):
    return MyAtom(a.variable, a.value, interventions(a.subscript))

def interventions(subscript):
    return {
        a.variable: interventions(a.subscript) if isinstance(a, ctfql.Nested) else a.value
        for a in subscript
    }
```

## Idea and misc
The idea came from the need to write causal queries, in particular within Pearl's structural causal model framework ([Pearl, 2009](https://doi.org/10.1017/CBO9780511803161)). For now, it supports the following academic project, developed as part of a PhD program:
- [conservative-pid](https://github.com/Erhtric/copid), which bounds counterfactual queries by linear programming under minimal assumptions that, we argue, are implied by the queries themselves. Its adapter, not this library, requires the terms of an expression to share their evidence.

## Development

```bash
uv run pytest        # tests and doctests
uv run ruff check
```

## License

MIT
