[← Back to the README](../README.md)

# Formulas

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
```
