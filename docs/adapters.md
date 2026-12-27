[← Back to the README](../README.md)

# Connecting ctfql to your library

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
| variables without a value (`P(Y \| X)`) | define `free_variable` |
| comparisons (`Y>=2`, `Y_{X=1} > Y_{X=0}`) | define `comparison`; `Y!=0` needs `negation` instead |
| words as values (`S="low"`) | add `"categories"` to `supports` |
| weighted sums, `*`, `/` | define `linear_combination`, `product`, `ratio` |
| `sum_{M=m}` | define `sum`, and add `"symbols"` to `supports` |
| symbolic values (`X=x`) | add `"symbols"` to `supports` |
| nested interventions (`Y_{M_{X=0}}`) | add `"nested"` to `supports` |
| interventions in the evidence (`P(Y=1 \| do(X=1), Z=0)`) | add `"counterfactual_evidence"` to `supports` |
| named distributions (`P_{trial}(...)`) | add `"sources"` to `supports` |

Most methods receive parts that are already converted: `disjunction` gets a list of whatever your `atom` returns, and `ratio` two of whatever your `query` returns. Four methods receive a part of the tree instead:

| Method | Receives |
|---|---|
| `atom` | an `Atom`, with `variable`, `value` and `subscript` |
| `free_variable` | a `PotentialOutcome`, with `variable` and `interventions` |
| `comparison` | a `Comparison`, with `left`, `operator` and `right`. `left` is a `PotentialOutcome`; `right` is another one, or a value |
| `sum` | the bindings, as `Assignment`s, and the body, to convert with `self.convert(body)`, once for each value if you compute numbers |

[The syntax tree](syntax-tree.md) describes these nodes. To support comparisons only with values, raise a `ValueError` when `right` is a `PotentialOutcome`.

The names in `supports` are for features that arrive inside an atom or a query, where code that does not expect them could ignore them and give a wrong answer.

The class cannot check that your adapter gives each construct the meaning described in [What a query means](meaning.md); that is up to you. An adapter can also compute numbers instead of building objects: the [tutorial](../examples/tutorial.ipynb) builds one step by step, and [`tests/test_adapter.py`](../tests/test_adapter.py) has another that supports the whole language. Using the class is optional, since the tree can also be walked directly.
