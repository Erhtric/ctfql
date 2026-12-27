[← Back to the README](../README.md)

# Building queries in Python

Python objects and text build the same queries. Objects are handy when a program generates them.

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

Comparisons, words as values and free variables:

```python
>>> from ctfql import Category
>>> S = variables("S")[0]
>>> format(P(Y.at_least(2)))
'P(Y>=2)'
>>> format(P(Y.subscript(X.equals(1)).greater_than(Y)))    # Y_{X=1} > Y_{}
'P(Y_{}<Y_{X=1})'
>>> format(P(~Y.equals(0), given=S.equals(Category("low"))))
'P(not Y=0 | S="low")'
>>> format(P(Y, given=X))
'P(Y | X)'
```

- A `Variable` is only a name, and `subscript` turns it into a `PotentialOutcome`. `equals` returns an `Atom`; `==` keeps its usual Python meaning.
- `less_than`, `at_most`, `greater_than` and `at_least` compare with a value, a variable or a potential outcome, and so does `equals`. For `!=`, negate with `~`.
- A string is a symbol, and `Category` makes a word a value: `S.equals("s")` is `S=s`, and `S.equals(Category("low"))` is `S="low"`.
- A variable or potential outcome without a value is free: `P(Y, given=X)` is `P(Y | X)`.
- `&`, `|` and `~` combine atoms and comparisons into logical expressions. `|` is *or*; evidence goes in `given`, which takes one formula or several.
- `sum_over(Z.equals("z"), of=...)` sums over the values of a variable, and `P(..., source="trial")` names a distribution.
- `+`, `-`, `*` and `/` combine queries, expressions and numbers into an `Expression`, and `sum` works too. The result is always an `Expression`, even with a single term of weight 1. An empty `sum([])` is the integer `0`; wrap it as `Expression(())` if you need the empty expression. Each `+` copies the terms so far, so to combine many thousands of queries use `Expression(tuple((1, q) for q in queries))` instead of `sum`.
