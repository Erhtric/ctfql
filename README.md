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

The same query can be built from Python objects, see [Building queries from objects](#building-queries-from-objects). For a guided tour, open the [tutorial notebook](examples/tutorial.ipynb).

## Architecture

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
| `ctfql.adapter` | tree to your library: the base class `Adapter` |
| `ctfql.errors` | `QuerySyntaxError`, raised by the parser, and `UnsupportedError`, raised by adapters |

`ast` depends on no other module; the parser, the builder and the formatter depend on it but not on each other. `Adapter` only defines the contract: the adapter itself lives in the consuming library, along with everything that needs a model: domains and cardinalities, assumptions, logical simplification, identification and estimation.

## Dependencies

By design the library has no dependencies. It runs on Python 3.10 or later. The syntax tree holds only strings, integers, fractions and tuples, so any causal-inference library can use it through a small adapter of its own; translating a query into the downstream task is that adapter's job.

## Install

```bash
pip install "ctfql @ git+https://github.com/Erhtric/ctfql@v0.6.5"
# or, with uv
uv add "ctfql @ git+https://github.com/Erhtric/ctfql" --tag v0.6.5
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
| `P(Y_{X=1}=1 or not Y_{X=0}=1)` | logical expression | `Query` |
| `P(Y=1 \| X=0 or Z=1)` | logical expression in the evidence | `Query` |
| `P(Y_{X=1}=1) - P(Y_{X=0}=1)` | linear combination (ACE) | `Expression` |
| `P(Y=1 \| X=1) - P(Y=1 \| X=0)` | terms may have different evidence | `Expression` |
| `0.5 * P(Y=1) + 1/3 P(Y=0)` | exact weights, with optional `*` | `Expression` |
| `0` | the empty expression | `Expression` |
| `1 - P(Y=1)` | constants | `Expression` |
| `P(Y=1, X=1) / P(X=1)` | product `*` and quotient `/` | `Expression` |
| `sum_{Z=z} P(Y=1 \| X=1, Z=z) * P(Z=z)` | sum over the values of Z | `Expression` |
| `P_{trial}(Y=1 \| X=1)` | probability from a named distribution | `Query` |
| `P(Y_{X=1, M_{X=0}}=1)` | nested intervention: M set to M_{X=0} | `Query` |

`parse` returns a `Query` when the text is a single query with weight 1, and an `Expression` otherwise. `parse_query` and `parse_expression` each accept only their own construct.

ctfql describes queries, and the formulas that algorithms turn them into (see [Identification formulas](#identification-formulas)). It does not run those algorithms. Assumptions and constraints on a model, such as monotonicity, belong to the library that uses the query, and each library provides its own API for them.

Conventions:
- **Names** are a letter followed by letters and digits. `_` starts a subscript, so a name that contains it (or any other character) must be written in backticks, e.g. `` `my_var` ``.
- **Values** are non-negative integers or symbols. A variable with *d* values takes the values 0, …, *d*−1. A symbol is written like a name and may end in primes (`x`, `x'`, `y0''`); other symbols go in backticks. What a symbol stands for is up to the consuming library.
- **Weights** are exact fractions. They can be integers, decimals, use an exponent (`1e-3`) or be a ratio (`1/3`). Repeated terms in an expression have their weights added, and terms that cancel are dropped; if every term cancels the result is the empty expression, written `0`.
- **Evidence** can be factual (`X=0`) or counterfactual (`Y_{X=0}=0`), and each term of an expression has its own. A variable with a given subscript may appear only once among the atoms of the evidence, except inside `or` and `not`. Restrictions such as a shared denominator belong to the consuming library.
- **Products and quotients** group from the left, so `P(A=1) / P(B=1) * P(C=1)` is `(P(A=1) / P(B=1)) * P(C=1)`. The `*` may be left out only after a leading weight. Parentheses work as usual.
- **Sums** are written `sum_{M=m}`, or `sum_{M=m, Z=z}` for several variables: the symbol `m` runs over every value of `M`. A sum covers the rest of its term, up to the next `+`, `-` or `)`. If an inner sum uses the symbol of an outer one, it hides it. The names of the symbols count, so `sum_{M=m} P(M=m)` and `sum_{M=k} P(M=k)` are different expressions.
- **Sources** name the distribution a probability comes from: `P_{trial}(...)`. What a source means is up to the consuming library. `P` and `sum` can still name variables.
- **No algebra** is done on formulas. Weights are collected in front (`sum_{M=m} 2 * P(M=m)` is `2 * sum_{M=m} P(M=m)`) and equal terms are added, but products are not expanded and quotients are not cancelled.
- **Logical expressions** use the words `and`, `or`, `not` and parentheses, before and after `|`. `not` binds tightest, then `and`, then `or`, then the comma: `P(A=1 or B=1, C=1)` is `P((A=1 or B=1) and C=1)`. At the top level `and` and the comma are the same. Expressions are kept as written, without logical simplification: `not not Y=1` is not `Y=1`. The words can still name variables and symbols.
- **`do(...)`** is shorthand for subscripts. It may appear anywhere after `|` and applies to every atom of the query, evidence included: `P(Y=1 | do(X=1), Z=0)` is `P(Y_{X=1}=1 | Z_{X=1}=0)`, not `P(Y_{X=1}=1 | Z=0)`. The tree holds only the subscripts, so both spellings are equal and `format` writes the subscript form. It accepts plain assignments only and cannot be combined with atoms that already have a subscript. A variable can still be named `do`.
- **Order** does not matter: subscripts, the atoms of a query, its evidence and the factors of a product are sorted, so `P(Y=1, X=0)` and `P(X=0, Y=1)` are the same query. An expression keeps its terms in order of first appearance, but equality ignores that order.
- **Nesting** is one level deep (`Y_{M_{X=0}}`, not `Y_{M_{W_{X=0}}}`).
- **Limits** keep hostile text cheap: a number may have at most 4000 digits once its exponent is written out (`1e3000` is fine, `1e100000000` is an error), and parentheses, `not`, sums and repeated divisions may be nested at most 100 deep. Both raise `QuerySyntaxError`. Nodes built in Python are not limited, but very deep ones (about 250 levels) can exceed Python's recursion limit in `repr`, `copy`, `hash`, `format` and `tree`, and integers of more than 4300 digits cannot be written by `format`.

### Grammar

```
expression     := ["+" | "-"] term (("+" | "-") term)*
term           := weight | [weight ["*"]] factor (("*" | "/") factor)*
weight         := NUMBER (("*" | "/") NUMBER)*
factor         := NUMBER | query | sum | "(" expression ")"
sum            := "sum" "_" "{" NAME "=" SYMBOL ("," NAME "=" SYMBOL)* "}" term
query          := "P" ["_" "{" NAME "}"] "(" formula ("," formula)* ["|" condition ("," condition)*] ")"
condition      := formula | do
formula        := conjunct ("or" conjunct)*
conjunct       := literal ("and" literal)*
literal        := "not" literal | "(" formula ")" | atom
do             := "do" "(" NAME "=" value ("," NAME "=" value)* ")"
atom           := NAME [subscript] "=" value
subscript      := "_" "{" intervention ("," intervention)* "}"
intervention   := NAME "=" value | NAME flat_subscript
flat_subscript := "_" "{" NAME "=" value ("," NAME "=" value)* "}"
value          := INT | SYMBOL
```

### Errors

Invalid text raises `ctfql.QuerySyntaxError`, a subclass of `ValueError`. Its message points at the offending character (on the offending line, for multi-line text), and the error also carries `.message`, `.text` and `.position`; it can be pickled:

```
>>> ctfql.parse("P(Y_{X=1}=1 | X=0")
QuerySyntaxError: Expected ')', found end of input (at position 17)
  P(Y_{X=1}=1 | X=0
                   ^
```

## What a query means

ctfql writes queries, and the meaning comes from the causal model that they are asked about. This is the reading that the notation assumes, and the one that an adapter should implement.

A **structural causal model** (SCM) has background variables *U* with a probability distribution, and an equation that computes each other variable from its causes and from *U*. Once *U* takes a value *u*, every variable has a value. For a given *u*:

| Text | Meaning |
|---|---|
| `Y=1` | Y is 1 in the model as it is |
| `Y_{X=1}=1` | Y is 1 after replacing the equation of X by the constant 1, for the same *u* |
| `Y_{M_{X=0}}=1` | Y is 1 after setting M to the value it has when X is set to 0, for the same *u* |
| `A or B`, `A and B`, `not A` | the usual logic, for the same *u* |

Probabilities come from the distribution of *U*:

| Text | Meaning |
|---|---|
| `P(A)` | the probability of the values *u* for which A is true |
| `P(A \| B)` | `P(A, B) / P(B)`, undefined when `P(B)` is 0 |
| `P(A \| do(X=1), B)` | `P(A \| B)` in the model where X is set to 1, so B is observed after the intervention |
| `P_{trial}(A)` | `P(A)` in the model or population called `trial` |
| `sum_{M=m} ...` | the sum over all the values that M can take in the model |

- **Potential outcomes share the same *u*.** This is what gives a joint query such as `P(Y_{X=1}=1, Y_{X=0}=0)` its meaning: both outcomes belong to the same individual.
- **The equations must have a single solution** for every *u*, also after an intervention. This always holds when there are no causal cycles.
- **The query does not contain the model**, because the same query is asked of different things: one SCM when computing a number, all the SCMs that share a graph in identification, all those compatible with the data when computing bounds. In the potential-outcomes framework, `Y_{X=1}` can also be taken as given, without an SCM.

See [Pearl (2009)](https://doi.org/10.1017/CBO9780511803161), chapter 7, for the definitions.

## Building queries from objects

```python
>>> from ctfql import P, format, variables
>>> X, Y, M = variables("X", "Y", "M")
>>> y1 = Y.subscript(X.equals(1)).equals(1)         # Y_{X=1}=1
>>> y0 = Y.subscript(X.equals(0)).equals(1)         # Y_{X=0}=1
>>> format(P(y1) - P(y0))
'P(Y_{X=1}=1) - P(Y_{X=0}=1)'
>>> format(P(y1 | ~y0, given=X.equals(0)))
'P(Y_{X=1}=1 or not Y_{X=0}=1 | X=0)'
>>> format(P(Y.subscript(M.subscript(X.equals(0))).equals(1)))
'P(Y_{M_{X=0}}=1)'
```

- A `Variable` is only a name. `equals` returns an `Atom`; `==` keeps its usual Python meaning.
- `&`, `|` and `~` combine atoms into logical expressions. `|` is *or*; evidence goes in `given`, which takes one formula or several.
- `sum_over(Z.equals("z"), of=...)` sums over the values of a variable, and `P(..., source="trial")` names a distribution.
- `+`, `-`, `*` and `/` combine queries, expressions and numbers into an `Expression`, and `sum` works too. The result is always an `Expression`, even with a single term of weight 1. An empty `sum([])` is the integer `0`; wrap it as `Expression(())` if you need the empty expression. Each `+` copies the terms so far, so to combine many thousands of queries use `Expression(tuple((1, q) for q in queries))` instead of `sum`.

## Formulas containing binding-over-variable operators
More complex output may require more complex terms. For instance, we may incur in results that combine several studies name the source of each term:

```
sum_{Z=z} P_{survey}(Z=z) * P_{trial}(Y=y | do(X=x), Z=z)
```

<!-- ## Identification formulas

Identification algorithms such as ID, IDC, ID* and IDC* rewrite a causal query as a formula over distributions that can be estimated. ctfql is the common language on both sides of such an algorithm: a `Query` goes in and an `Expression` comes out. The algorithm itself, and the causal graph it needs, live in another library:

```python
def identify(query: ctfql.Query, graph) -> ctfql.Expression: ...  # in your library
```

For example, the front-door formula for `P(Y=y | do(X=x))`, built from objects as an algorithm would do it:

```python
>>> from ctfql import P, format, parse, sum_over, variables
>>> X, Y, M = variables("X", "Y", "M")
>>> x, other, y, m = X.equals("x"), X.equals("x'"), Y.equals("y"), M.equals("m")
>>> inner = sum_over(other, of=P(y, given=(m, other)) * P(other))
>>> front_door = sum_over(m, of=P(m, given=x) * inner)
>>> format(front_door)
"sum_{M=m} P(M=m | X=x) * sum_{X=x'} P(X=x') * P(Y=y | M=m, X=x')"
>>> parse(format(front_door)) == front_door
True
```

Results that combine several studies name the source of each term:

```
sum_{Z=z} P_{survey}(Z=z) * P_{trial}(Y=y | do(X=x), Z=z)
``` -->

## The syntax tree

All nodes are frozen, hashable dataclasses in `ctfql.ast`, and they validate themselves when constructed. `Value` is `int | str`: an integer value or a symbol. `Intervention` is `Assignment | Nested`: a subscript entry either sets a variable to a value, or sets it to the value it would take under another (flat) intervention.

| Node | Fields | Example |
|---|---|---|
| `Assignment` | `variable: str`, `value: Value` | `X=1`, `X=x` |
| `Nested` | `variable: str`, `subscript: tuple[Assignment, ...]` | `M_{X=1}` in `Y_{M_{X=1}}` |
| `Atom` | `variable: str`, `value: Value`, `subscript: tuple[Intervention, ...]` | `Y_{X=1}=1` |
| `And` | `operands: tuple[Formula, ...]` | `X=0 and Z=1` inside `or` or `not` |
| `Or` | `operands: tuple[Formula, ...]` | `X=0 or Z=1` |
| `Not` | `operand: Formula` | `not X=0` |
| `Query` | `atoms: tuple[Formula, ...]`, `evidence: tuple[Formula, ...]`, `source: str \| None` | `P(Y_{X=1}=1 \| X=0)` |
| `Product` | `factors: tuple[Factor, ...]` | `P(…) * P(…)`; with no factors, the constant 1 |
| `Ratio` | `numerator: Factor`, `denominator: Factor` | `P(…) / P(…)` |
| `Sum` | `bindings: tuple[Assignment, ...]`, `body: Factor` | `sum_{M=m} P(…)` |
| `Expression` | `terms: tuple[tuple[Fraction, Term], ...]` | `P(…) - 0.5 * P(…)` |

`Formula` is `Atom | And | Or | Not`. The entries of `atoms`, and those of `evidence`, are joined by *and*. They are all plain `Atom`s unless the query uses `or` or `not`, since a top-level `And` is split into its operands.

`Term` is `Query | Product | Ratio | Sum`, and `Factor` is `Term | Expression`. The terms of a linear combination of queries are all `Query` nodes. An `Expression` appears inside a product, ratio or sum only when it has two or more terms, as in `(P(…) + P(…)) * P(…)`; the operators and `sum_over` take care of this.

`Expression` accepts `int`, `float` and `Fraction` weights and stores them as `Fraction`; a float is read as the decimal it prints as, so `0.1` becomes `1/10`.

`ctfql.format(node)` writes any `Query` or `Expression` back as text, and `parse(format(node)) == node` holds for every node but one: an `Expression` with a single term of weight 1 is written like its `Query` (`P(Y=1)`), so it is read back as a `Query`. Weights are written as exact decimals when they have one (`0.25`) and as ratios otherwise (`1/3`).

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

## Writing an adapter

To use `ctfql` in your library, subclass `ctfql.Adapter`. It walks the tree and calls one method for each kind of node; you decide what each one becomes. Only `atom` and `query` are required:

```python
import ctfql


class MyAdapter(ctfql.Adapter):
    supports = {"nested"}

    def __init__(self, scm):
        super().__init__({v.name: v for v in scm.variables})  # names in queries -> your variables

    def check_value(self, variable, value):
        if value not in self.variables[variable].domain:
            raise ValueError(f"{variable} cannot be {value}")

    def atom(self, atom):
        return MyAtom(self.variables[atom.variable], atom.value, interventions(atom.subscript))

    def query(self, event, evidence, source):
        return MyQuery(event, evidence)

    def linear_combination(self, terms):  # optional
        return sum(weight * query for weight, query in terms)


def interventions(subscript):
    return {
        i.variable: interventions(i.subscript) if isinstance(i, ctfql.Nested) else i.value
        for i in subscript
    }


MyAdapter(scm).convert(ctfql.parse("P(Y_{X=1}=1) - P(Y_{X=0}=1)"))
```

**The adapter connects the query to the model.** It takes the model, such as an SCM, and matches the names in the query to the model's variables. ctfql never sees the model itself, only the names. A name that the model does not have raises `UnknownVariableError`, and `check_value` can reject values outside a variable's domain. Both are optional: without `variables`, names are not checked.

**Whatever you do not support is rejected**, with an `UnsupportedError` (a `ValueError`) that names the feature and shows where it is. The whole query is checked before any of it is converted. There are two ways to support more:

| To support | Do this |
|---|---|
| `or`, `not`, and `and` inside them | define `disjunction`, `negation`, `conjunction` |
| weighted sums, `*`, `/` | define `linear_combination`, `product`, `ratio` |
| `sum_{M=m}` | define `sum`, and add `"symbols"` to `supports` |
| symbolic values (`X=x`) | add `"symbols"` to `supports` |
| nested interventions (`Y_{M_{X=0}}`) | add `"nested"` to `supports` |
| interventions in the evidence (`P(Y=1 \| do(X=1), Z=0)`) | add `"counterfactual_evidence"` to `supports` |
| named distributions (`P_{trial}(...)`) | add `"sources"` to `supports` |

The names in `supports` are for features that arrive inside an atom or a query, where code that does not expect them could ignore them and give a wrong answer.

The class cannot check that your adapter gives each construct the meaning described in [What a query means](#what-a-query-means); that is up to you. An adapter can also compute numbers instead of building objects; `tests/test_adapter.py` has one that supports the whole language. Using the class is optional, since the tree can also be walked directly.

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
