[← Back to the README](../README.md)

# The language

The complete syntax. For what each query means, see [What a query means](meaning.md).

| Text | Meaning | Parsed as |
|---|---|---|
| `P(Y=1)` | observational probability | `Query` |
| `P(Y_{X=1}=1, Y_{X=0}=0)` | joint counterfactual (PNS) | `Query` |
| `P(Y_{X=1}=1 \| X=0, Y=0)` | conditional; evidence after `\|` | `Query` |
| `P(Y_{X=1}=1 \| Y_{X=0}=0)` | counterfactual evidence | `Query` |
| `P(Y=1 \| do(X=1))` | interventional; same as `P(Y_{X=1}=1)` | `Query` |
| `P(Y_{X=x}=y \| X=x')` | symbolic values | `Query` |
| `P(Y \| X)` | whole distribution: variables without a value | `Query` |
| `P(Y_{X=1}=1 or not Y_{X=0}=1)` | logical expression | `Query` |
| `P(Y=1 \| X=0 or Z=1)` | logical expression in the evidence | `Query` |
| `P(Y>=2)`, `P(Y!=0)` | comparison with a value | `Query` |
| `P(Y_{X=1} > Y_{X=0})` | comparison between outcomes | `Query` |
| `P(Y_{X=1} > Y_{})` | comparison with Y without interventions | `Query` |
| `P(Severity="low")` | a value that is a word | `Query` |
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

ctfql describes queries, and the formulas that algorithms turn them into (see [Formulas](formulas.md)). It does not run those algorithms. Assumptions and constraints on a model, such as monotonicity, belong to the library that uses the query, and each library provides its own API for them.

## Conventions

- **Names** are a letter followed by letters and digits. `_` starts a subscript, so a name that contains it (or any other character) must be written in backticks, e.g. `` `my_var` ``.
- **Values** are non-negative integers, categories or symbols. A variable with *d* numeric values takes the values 0, …, *d*−1. A category is a word in double quotes (`"low"`); it may contain anything but double quotes. A symbol stands for a value that is not given. It is written like a name and may end in primes (`x`, `x'`, `y0''`); other symbols go in backticks. What a symbol stands for is up to the consuming library.
- **Free variables** have no value: `P(Y | X)` stands for one probability for each value of Y and X, and `P(Y=1 | X)` for one for each value of X. Within a formula, a free variable has the same value everywhere. It must be a separate entry of the query, not part of `or`, `and` or `not`. Interventions and sums still need a value or a symbol: `do(X=x)` and `sum_{M=m}`. `P(Y)` and `P(Y=y)` are different queries.
- **Comparisons** use `=`, `!=`, `<`, `<=`, `>` and `>=`. The left side is a variable, with or without a subscript. The right side is a value or a variable *with* a subscript, because a bare name there is a symbol: `P(Y_{X=1} > Y)` compares with a value called Y, and `P(Y_{X=1} > Y_{})` with the variable Y. `Y!=0` is read as `not Y=0`. `Y_{X=1} > Y_{X=0}` and `Y_{X=0} < Y_{X=1}` are the same, and `format` writes the second. Whether the values of a variable have an order, and which one, is up to the consuming library. Interventions only accept `=`.
- **Weights** are exact fractions. They can be integers, decimals, use an exponent (`1e-3`) or be a ratio (`1/3`). Repeated terms in an expression have their weights added, and terms that cancel are dropped; if every term cancels the result is the empty expression, written `0`.
- **Evidence** can be factual (`X=0`) or counterfactual (`Y_{X=0}=0`), and each term of an expression has its own. A variable with a given subscript may appear only once in the evidence, with or without a value, except inside `or`, `not` and comparisons: `P(Y=1 | X=0, X=1)` and `P(Y | X, X=1)` are errors. Restrictions such as a shared denominator belong to the consuming library.
- **Products and quotients** group from the left, so `P(A=1) / P(B=1) * P(C=1)` is `(P(A=1) / P(B=1)) * P(C=1)`. The `*` may be left out only after a leading weight. Parentheses work as usual.
- **Sums** are written `sum_{M=m}`, or `sum_{M=m, Z=z}` for several variables: the symbol `m` runs over every value of `M`. A sum covers the rest of its term, up to the next `+`, `-` or `)`. If an inner sum uses the symbol of an outer one, it hides it. The names of the symbols count, so `sum_{M=m} P(M=m)` and `sum_{M=k} P(M=k)` are different expressions.
- **Sources** name the distribution a probability comes from: `P_{trial}(...)`. What a source means is up to the consuming library. `P` and `sum` can still name variables.
- **No algebra** is done on formulas. Weights are collected in front (`sum_{M=m} 2 * P(M=m)` is `2 * sum_{M=m} P(M=m)`) and equal terms are added, but products are not expanded and quotients are not cancelled.
- **Logical expressions** use the words `and`, `or`, `not` and parentheses, before and after `|`. `not` binds tightest, then `and`, then `or`, then the comma: `P(A=1 or B=1, C=1)` is `P((A=1 or B=1) and C=1)`. At the top level `and` and the comma are the same. Expressions are kept as written, without logical simplification: `not not Y=1` is not `Y=1`. The words can still name variables and symbols.
- **`do(...)`** is shorthand for subscripts. It may appear anywhere after `|` and applies to every atom of the query, evidence included: `P(Y=1 | do(X=1), Z=0)` is `P(Y_{X=1}=1 | Z_{X=1}=0)`, not `P(Y_{X=1}=1 | Z=0)`. The tree holds only the subscripts, so both spellings are equal and `format` writes the subscript form. It accepts plain assignments only and cannot be combined with a subscript, not even the empty `_{}`. A variable can still be named `do`.
- **Order** does not matter: subscripts, the atoms of a query, its evidence and the factors of a product are sorted, so `P(Y=1, X=0)` and `P(X=0, Y=1)` are the same query. An expression keeps its terms in order of first appearance, but equality ignores that order.
- **Nesting** is one level deep (`Y_{M_{X=0}}`, not `Y_{M_{W_{X=0}}}`).
- **Limits** keep hostile text cheap: a number may have at most 4000 digits once its exponent is written out (`1e3000` is fine, `1e100000000` is an error), and parentheses, `not`, sums and repeated divisions may be nested at most 100 deep. Both raise `QuerySyntaxError`. Nodes built in Python are not limited, but very deep ones (about 250 levels) can exceed Python's recursion limit in `repr`, `copy`, `hash`, `format` and `tree`, and integers of more than 4300 digits cannot be written by `format`.

## Grammar

```
expression     := ["+" | "-"] term (("+" | "-") term)*
term           := weight | [weight ["*"]] factor (("*" | "/") factor)*
weight         := NUMBER (("*" | "/") NUMBER)*
factor         := NUMBER | query | sum | "(" expression ")"
sum            := "sum" "_" "{" NAME "=" SYMBOL ("," NAME "=" SYMBOL)* "}" term
query          := "P" ["_" "{" NAME "}"] "(" entry ("," entry)* ["|" condition ("," condition)*] ")"
condition      := entry | do
entry          := formula | NAME [subscript]
formula        := conjunct ("or" conjunct)*
conjunct       := literal ("and" literal)*
literal        := "not" literal | "(" formula ")" | atom
do             := "do" "(" NAME "=" value ("," NAME "=" value)* ")"
atom           := NAME [subscript] operator (value | NAME subscript)
operator       := "=" | "!=" | "<" | "<=" | ">" | ">="
subscript      := "_" "{" [intervention ("," intervention)*] "}"
intervention   := NAME "=" value | NAME flat_subscript
flat_subscript := "_" "{" NAME "=" value ("," NAME "=" value)* "}"
value          := INT | SYMBOL | CATEGORY
```

## Errors

Invalid text raises `ctfql.QuerySyntaxError`, a subclass of `ValueError`. Its message points at the offending character (on the offending line, for multi-line text), and the error also carries `.message`, `.text` and `.position`; it can be pickled:

```
>>> ctfql.parse("P(Y_{X=1}=1 | X=0")
QuerySyntaxError: Expected ')', found end of input (at position 17)
  P(Y_{X=1}=1 | X=0
                   ^
```
