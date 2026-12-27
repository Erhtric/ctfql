[← Back to the README](../README.md)

# The syntax tree

Text and Python objects are two ways to build the same syntax tree. Everything else works on the tree:

```
text    ── parse ────┐                 ┌── format ──> text
                     ├──> syntax tree ─┤
objects ── builder ──┘                 └── adapter ─> your library
```

| Module | Role |
|---|---|
| `ctfql.ast` | the syntax tree: immutable nodes that validate and sort themselves |
| `ctfql.parser` | text to tree: `parse`, `parse_query`, `parse_expression` |
| `ctfql.builder` | objects to tree: `variables`, `Variable`, `P`, `sum_over` |
| `ctfql.formatter` | tree to text: `format` writes the query, `tree` draws its structure |
| `ctfql.tex` | tree to LaTeX: `to_latex` |
| `ctfql.adapter` | tree to your library: the base class `Adapter` |
| `ctfql.errors` | `QuerySyntaxError`, raised by the parser, and `UnsupportedError`, raised by adapters |

`ast` depends on no other module; the parser, the builder and the formatter depend on it but not on each other. `Adapter` only defines the contract: the adapter itself lives in the consuming library, along with everything that needs a model: domains and cardinalities, assumptions, logical simplification, identification and estimation.

## Nodes

All nodes are frozen, hashable dataclasses in `ctfql.ast`, and they validate themselves when constructed. `Value` is `int | str`: an integer value or a symbol. `Intervention` is `Assignment | Nested`: a subscript entry either sets a variable to a value, or sets it to the value it would take under another (flat) intervention.

| Node | Fields | Example |
|---|---|---|
| `Assignment` | `variable: str`, `value: Value` | `X=1`, `X=x` |
| `Nested` | `variable: str`, `subscript: tuple[Assignment, ...]` | `M_{X=1}` in `Y_{M_{X=1}}` |
| `Atom` | `variable: str`, `value: Value`, `subscript: tuple[Intervention, ...]` | `Y_{X=1}=1` |
| `PotentialOutcome` | `variable: str`, `interventions: tuple[Intervention, ...]` | `Y_{X=1}` or `Y_{}`, a side of a comparison, or a free variable in a query |
| `Comparison` | `left: PotentialOutcome`, `operator: str`, `right: PotentialOutcome \| Value` | `Y>=2`, `Y_{X=0}<Y_{X=1}` |
| `And` | `operands: tuple[Formula, ...]` | `X=0 and Z=1` inside `or` or `not` |
| `Or` | `operands: tuple[Formula, ...]` | `X=0 or Z=1` |
| `Not` | `operand: Formula` | `not X=0` |
| `Query` | `atoms: tuple[Formula \| PotentialOutcome, ...]`, `evidence: tuple[Formula \| PotentialOutcome, ...]`, `source: str \| None` | `P(Y_{X=1}=1 \| X=0)` |
| `Product` | `factors: tuple[Factor, ...]` | `P(…) * P(…)`; with no factors, the constant 1 |
| `Ratio` | `numerator: Factor`, `denominator: Factor` | `P(…) / P(…)` |
| `Sum` | `bindings: tuple[Assignment, ...]`, `body: Factor` | `sum_{M=m} P(…)` |
| `Expression` | `terms: tuple[tuple[Fraction, Term], ...]` | `P(…) - 0.5 * P(…)` |

`Value` is `int | str | Category`: a number, a symbol, or a word such as `"low"`, stored as `Category("low")`.

A `Comparison` between two outcomes uses only `<`, `<=` and `=`; the others are turned around. An equality with a value is an `Atom`, and `!=` is a `Not`.

`Formula` is `Atom | Comparison | And | Or | Not`. The entries of `atoms`, and those of `evidence`, are joined by *and*. They are all plain `Atom`s unless the query uses `or`, `not`, comparisons or free variables, since a top-level `And` is split into its operands.

`Term` is `Query | Product | Ratio | Sum`, and `Factor` is `Term | Expression`. The terms of a linear combination of queries are all `Query` nodes. An `Expression` appears inside a product, ratio or sum only when it has two or more terms, as in `(P(…) + P(…)) * P(…)`; the operators and `sum_over` take care of this.

`Expression` accepts `int`, `float` and `Fraction` weights and stores them as `Fraction`; a float is read as the decimal it prints as, so `0.1` becomes `1/10`.

`ctfql.format(node)` writes any `Query` or `Expression` back as text, and `parse(format(node)) == node` holds for every node but one: an `Expression` with a single term of weight 1 is written like its `Query` (`P(Y=1)`), so it is read back as a `Query`. Weights are written as exact decimals when they have one (`0.25`) and as ratios otherwise (`1/3`).

`ctfql.to_latex(node)` writes a query or an expression in LaTeX, for math mode with the package amsmath. It is for people to read: `parse` does not accept it, and `sum_{M=m}` is shortened to a sum over *m*.

`ctfql.tree(node)` draws the structure of any node, which helps when checking how a query was read or when writing an adapter:

```
>>> print(ctfql.tree(ctfql.parse("P(Y_{X=1}=1 or not Z=0 | X=0)")))
Query
├── atoms
│   └── Or
│       ├── Atom Y=1
│       │   └── Assignment X=1
│       └── Not
│           └── Atom Z=0
└── evidence
    └── Atom X=0
```
