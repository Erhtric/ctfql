# ctfql: a counterfactual query language

**ctfql is a small language for asking causal and counterfactual questions about discrete variables.** It deals with the syntax of potential outcomes, as population-level quantities or distributions. Individual level quantities need an SCM which belongs to a different semantical level.

```python
>>> import ctfql
>>> query = ctfql.parse("P(Y=1 | do(X=1))")
```

ctfql deals only with some query's syntax but it does not compute the answer: that takes a causal model, and [your library provides it](#getting-an-answer).

## Install

```bash
pip install "ctfql @ git+https://github.com/Erhtric/ctfql@v0.6.6"
```

## What you can ask

Say X is a treatment (1 = treated, 0 = not) and Y is recovery (1 = recovered, 0 = not).

| Question | Query |
|---|---|
| How likely is recovery? | `P(Y=1)` |
| How likely is it among treated people? | `P(Y=1 \| X=1)` |
| How likely would it be if everyone were treated? | `P(Y=1 \| do(X=1))` |
| How much does the treatment help on average? | `P(Y=1 \| do(X=1)) - P(Y=1 \| do(X=0))` |
| Among people who were not treated and did not recover, how many would have recovered with the treatment? | `P(Y_{X=1}=1 \| X=0, Y=0)` |
| How many people recover only if treated? | `P(Y_{X=1}=1, Y_{X=0}=0)` |
| How many people do better with the treatment than without? | `P(Y_{X=1} > Y_{X=0})` |

There are three things to know:

- **`|` means "given that we observe".** `P(Y=1 | X=1)` looks at the people who happened to be treated.
- **`do(X=1)` means "if we made X equal to 1"** for everyone. The two differ when something else, such as age, affects both treatment and recovery.
- **`Y_{X=1}` is the value Y would have if X were 1.** It lets one query talk about several situations at once, as in the last three rows. `P(Y=1 | do(X=1))` is short for `P(Y_{X=1}=1)`.

A comma means "and". You can also use `or`, `not` and parentheses: `P(Y=2 or Y=3 | not X=0)`.

Variables can have any number of values. Write them as numbers, `P(Y=2)`, or as words in double quotes, `P(Severity="low")`. Compare them with `=`, `!=`, `<`, `<=`, `>` and `>=`, as in `P(Y>=2)`. To compare with Y as it is, without any intervention, write `Y_{}`: `P(Y_{X=1} > Y_{})`.

A word *without* quotes stands for a value you have not chosen yet: `P(Y=y)` is "the probability that Y takes some value y". Without any value, `P(Y | X)` is the whole distribution of Y for each value of X. A name with an underscore needs backticks: `` P(`blood_pressure`=2) ``.

## Using it in Python

Write a query as text, look at how it was read, and turn it back into text:

```python
>>> query = ctfql.parse("P(Y_{X=1}=1 | X=0, Y=0)")
>>> print(ctfql.tree(query))
Query
├── atoms
│   └── Atom Y=1
│       └── Assignment X=1
└── evidence
    ├── Atom X=0
    └── Atom Y=0
>>> ctfql.format(query)
'P(Y_{X=1}=1 | X=0, Y=0)'
```

For a paper or a notebook, `to_latex` writes it in LaTeX:

```python
>>> print(ctfql.to_latex(query))
P(Y_{X=1}=1 \mid X=0, Y=0)
```

Or build the same query from Python objects:

```python
>>> from ctfql import P, variables
>>> X, Y = variables("X", "Y")
>>> P(Y.subscript(X.equals(1)).equals(1), given=(X.equals(0), Y.equals(0))) == query
True
```

If something is wrong, the error points at it:

```
>>> ctfql.parse("P(Y=1 | X=0")
QuerySyntaxError: Expected ')', found end of input (at position 11)
  P(Y=1 | X=0
             ^
```

The [tutorial notebook](examples/tutorial.ipynb) goes through all of this step by step, and ends by computing answers on a small model.

## Getting an answer

A query is only a question. To answer it, a library needs an *adapter*: a small class that connects the names in the query to the variables of a model.

```
"P(Y=1 | do(X=1))"  ──>  ctfql  ──>  adapter + your model  ──>  answer
```

ctfql provides the base class, which rejects anything your library cannot handle instead of misreading it. See [Connecting ctfql to your library](docs/adapters.md).

## How it compares

- [pyAgrum](https://pyagrum.readthedocs.io) and [cfid](https://github.com/santikka/cfid) (R) take queries as function arguments or objects.
- [CausalQueries](https://cran.r-project.org/package=CausalQueries) (R) has a rich text language, for binary variables and its own models.
- [y0](https://github.com/y0-causal-inference/y0) (Python) has a language for causal formulas, with many identification algorithms.

ctfql is only the language. It is not tied to a kind of model, and it covers variables with more than two values, counterfactuals, logical expressions and formulas.

## Learn more

| Page | What it covers |
|---|---|
| [The language](docs/language.md) | the complete syntax, with its grammar and limits |
| [What a query means](docs/meaning.md) | the precise meaning in a structural causal model |
| [Building queries in Python](docs/python.md) | variables, operators and `sum_over` |
| [Formulas](docs/formulas.md) | sums, products and quotients, as returned by identification algorithms |
| [Connecting ctfql to your library](docs/adapters.md) | writing an adapter |
| [The syntax tree](docs/syntax-tree.md) | how the package is organised, and every node |
| [Changelog](CHANGELOG.md) | what changed in each version |

## Background

The notation follows the potential outcomes of [Rubin (1974)](https://doi.org/10.1037/h0037350) and the structural causal models of [Pearl (2009)](https://doi.org/10.1017/CBO9780511803161). For the difference between observational, interventional and counterfactual questions, see [Shpitser and Pearl (2008)](https://jmlr.org/papers/v9/shpitser08a.html) and [Bareinboim et al. (2022)](https://doi.org/10.1145/3501714.3501743).

ctfql is developed as part of a PhD program. It is used by [conservative-pid](https://github.com/Erhtric/copid), which computes bounds on counterfactual queries.

## Development

```bash
uv run pytest        # tests, and the examples in the documentation
uv run ruff check
```

## License

MIT
