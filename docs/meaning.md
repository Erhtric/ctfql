[← Back to the README](../README.md)

# What a query means

ctfql writes queries, and the meaning comes from the causal model that they are asked about. This is the reading that the notation assumes, and the one that an adapter should implement.

A **structural causal model** (SCM) has background variables *U* with a probability distribution, and an equation that computes each other variable from its causes and from *U*. Once *U* takes a value *u*, every variable has a value. For a given *u*:

| Text | Meaning |
|---|---|
| `Y=1` | Y is 1 in the model as it is |
| `Y_{X=1}=1` | Y is 1 after replacing the equation of X by the constant 1, for the same *u* |
| `Y_{M_{X=0}}=1` | Y is 1 after setting M to the value it has when X is set to 0, for the same *u* |
| `Y>=2` | the value of Y is at least 2, in the order the model gives to the values of Y |
| `Y_{X=1} > Y_{X=0}` | Y is larger when X is set to 1 than when X is set to 0, for the same *u* |
| `Y_{X=1} > Y_{}` | Y is larger when X is set to 1 than in the model as it is, for the same *u* |
| `A or B`, `A and B`, `not A` | the usual logic, for the same *u* |

Probabilities come from the distribution of *U*:

| Text | Meaning |
|---|---|
| `P(A)` | the probability of the values *u* for which A is true |
| `P(A \| B)` | `P(A, B) / P(B)`, undefined when `P(B)` is 0 |
| `P(Y \| X)` | the function that gives `P(Y=y \| X=x)` for all values y and x in the model |
| `P(A \| do(X=1), B)` | `P(A \| B)` in the model where X is set to 1, so B is observed after the intervention |
| `P_{trial}(A)` | `P(A)` in the model or population called `trial` |
| `sum_{M=m} ...` | the sum over all the values that M can take in the model |

- **Potential outcomes share the same *u*.** This is what gives a joint query such as `P(Y_{X=1}=1, Y_{X=0}=0)` its meaning: both outcomes belong to the same individual.
- **The equations must have a single solution** for every *u*, also after an intervention. This always holds when there are no causal cycles.
- **The query does not contain the model**, because the same query is asked of different things: one SCM when computing a number, all the SCMs that share a graph in identification, all those compatible with the data when computing bounds. In the potential-outcomes framework, `Y_{X=1}` can also be taken as given, without an SCM.

See [Pearl (2009)](https://doi.org/10.1017/CBO9780511803161), chapter 7, for the definitions.
