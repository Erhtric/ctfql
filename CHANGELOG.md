# Changelog

## 0.6.6 (2026-12-27)

**Adapters:** a formula can now be a `Comparison`, a value can be a `Category`, and an entry of a query can
be a `PotentialOutcome` without a value. Subclasses of `ctfql.Adapter` reject all three until they support them. Code that walks the tree itself must handle or reject
them. Existing queries give the same tree as before.

- **Added:** variables without a value, for whole distributions: `P(Y | X)`. They are stored as
  `PotentialOutcome` nodes, and adapters support them with `Adapter.free_variable`. As a result `P(Y)`,
  which was an error, is now valid.
- **Added:** `ctfql.to_latex`, which writes a query or a formula in LaTeX.
- **Added:** comparisons with a value, `P(Y>=2)` and `P(Y!=0)`, and between outcomes,
  `P(Y_{X=1} > Y_{X=0})`, with the node `Comparison` and the method `Adapter.comparison`.
- **Added:** `Y_{}`, the variable Y without interventions, to compare with it: `P(Y_{X=1} > Y_{})`.
- **Added:** words as values, `P(Severity="low")`, stored as `Category("low")`. Adapters declare
  `"categories"` in `supports`. A word without quotes is still a symbol.
- **Added:** the methods `less_than`, `at_most`, `greater_than` and `at_least` of variables and potential
  outcomes. `equals` also accepts another variable or potential outcome.
- **Changed:** the documentation is split into a short README and the pages in `docs/`.

## 0.6.5 (2026-12-27)

- **Added:** `ctfql.Adapter`, an abstract base class for converting queries into the objects or numbers of
  another library. Features that an adapter does not declare are rejected with the new
  `ctfql.UnsupportedError`, so they cannot be ignored by mistake. Using it is optional.
- **Added:** an adapter can be given the variables of a model, such as a structural causal model. Names that
  the model does not have raise the new `ctfql.UnknownVariableError`, and `Adapter.check_value` can check
  values against domains.
- **Documented:** what each construct means in a structural causal model.

## 0.6.0 (2026-12-27)

ctfql can now hold the formulas that identification algorithms (ID, IDC, ID*, IDC*, transportability)
return. It represents them; it does not run the algorithms.

**Adapters need an update:** the terms of an `Expression` can now be a `Product`, `Ratio` or `Sum` as well
as a `Query`, and a `Query` has a `source`. An adapter must convert or reject them; one that ignores
`source` would mix up distributions. Linear combinations of queries give the same tree as before.

- **Added:** products, quotients, parentheses and constants in expressions, `P(Y=1, X=1) / P(X=1)`, with
  the nodes `Product` and `Ratio`. In Python, `*` and `/` also work between queries and expressions, and
  `+` and `-` also accept numbers.
- **Added:** sums over the values of a variable, `sum_{Z=z} P(Y=1 | Z=z) * P(Z=z)`, with the node `Sum`
  and the builder function `sum_over`.
- **Added:** named distributions, `P_{trial}(Y=1)`, stored in `Query.source`.
- **Added:** the types `ctfql.Term` and `ctfql.Factor`.
- **Changed:** some text and operations that raised an error are now valid: `2`, `1/P(Y=1)`, `p * q`, `p + 1`.

## 0.5.1 (2026-12-27)

Fixes for extreme and malformed input. Ordinary queries parse as before.

- **Fixed:** a huge exponent (`1e100000000`) no longer hangs the parser. A number may have at most 4000
  digits once its exponent is written out; anything larger raises `QuerySyntaxError`.
- **Fixed:** deeply nested text raises `QuerySyntaxError` instead of `RecursionError`. Parentheses and
  `not` may be nested at most 100 deep.
- **Fixed:** `QuerySyntaxError` can be pickled and copied. It also has a new attribute, `.message`.
- **Fixed:** only the digits 0-9 are accepted in numbers, as the grammar says.
- **Fixed:** for multi-line text, an error shows the offending line with the caret in the right place, and
  `tree` keeps names that contain newlines on one line.
- **Faster:** `sum` of many queries, `format` of weights with huge denominators, and large subscripts.
- **Changed:** adding `False` to a query raises `TypeError`; only the integer `0` is accepted.
- **Documented:** `parse(format(node)) == node` does not hold for an `Expression` with a single term of
  weight 1, which is read back as a `Query`. `parse_expression` reads it back unchanged.

## 0.5.0 (2026-12-26)

**Adapters:** the entries of `Query.atoms` and `Query.evidence` can now be `And`, `Or` or
`Not` as well as `Atom`, and an adapter must convert or reject them. Queries without `or` and `not` give the same tree as before.

- **Added:** logical expressions, `P(Y_{X=1}=1 or not Y_{X=0}=1 | X=0 or Z=1)`, with the nodes `And`,
  `Or` and `Not` and the type `ctfql.Formula`. A top-level `and` is the same as the comma. `and`, `or`
  and `not` can still be used as names.
- **Added:** a builder for composing queries from Python objects: `variables`, `Variable`,
  `PotentialOutcome` and `P`.
- **Added:** operators on nodes: `&`, `|`, `~` on formulas and `+`, `-`, `*`, `/` on `Query` and
  `Expression`.
- **Added:** `tree(node)`, which draws the syntax tree of any node as text.
- **Fixed:** `ctfql.__version__` reported 0.3.1 in the 0.4.0 release.

## 0.4.0 (2026-12-26)

- **Added:** the `do` operator, `P(Y=1 | do(X=1), Z=0)`. It is shorthand that the parser rewrites into
  subscripts on every atom, evidence included (`P(Y_{X=1}=1 | Z_{X=1}=0)`), so the syntax tree is
  unchanged and adapters need no update. It cannot be combined with atoms that have a subscript.

## 0.3.1 (2026-12-23)

**Breaking:** nested interventions have their own node.

- **Added:** `Nested(variable, subscript)` for `M_{X=0}` in `Y_{M_{X=0}}`, and `ctfql.Intervention`
  (`Assignment | Nested`), the type of a subscript entry.
- **Removed:** `Potential`. `Assignment("M", Potential("M", sub))` is now `Nested("M", sub)`, so the
  variable is stored once and `Assignment.value` is always a plain `Value`.

## 0.3.0 (2026-12-23)

**Breaking:** nodes are canonical, weights are exact, and the language no longer restricts evidence.

- **Canonical order:** subscripts, the atoms of a query and its evidence are sorted on construction,
  so `P(Y=1, X=0) == P(X=0, Y=1)` and reordered queries merge in an expression. `format` writes the
  sorted order. `Expression` equality and hashing ignore the order of terms.
- **Exact weights:** `Expression` weights are `fractions.Fraction`. Floats are read as the decimal
  they print as (`0.1` is `1/10`), so `0.1 P + 0.2 P - 0.3 P` cancels. Weights can be written as
  ratios (`1/3 P(Y=1)`); `format` writes exact decimals when possible and ratios otherwise.
- **Empty expression:** written `0`; `format(Expression(()))` returns `"0"` and `parse("0")` reads it.
- **Evidence:**
  - may be counterfactual (`P(Y_{X=1}=1 | Y_{X=0}=0)`); a target may appear in the evidence once;
  - terms of an expression may have different evidence. The shared-denominator rule moved to
    the consuming library;
  - **Removed:** `Query.evidence_key`.
- **Symbolic values:** values can be symbols (`P(Y_{X=x}=y | X=x')`), stored as `str`. `ctfql.Value`
  is `int | str`. Primes are allowed in symbols but not in variable names.

## 0.2.0 (2026-12-23)

**Breaking:** ctfql now describes queries only.

- **Removed:** `Monotonicity`, `parse_monotonicity` and the `>=`/`<=` syntax. Monotonicity is an assumption
  for the optimiser, not part of a query, so each consuming library expresses it through its own API.
  Text containing `>=` or `<=` now raises `QuerySyntaxError` ("Unexpected character").
- `ctfql.Node` is now `Query | Expression`.

## 0.1.0 (2026-12-23)

First release. The parser was extracted from conservative-pid's `cpid/dsl.py`.

- **Parsing:**
  - queries (`P(Y_{X=1}=1, Y_{X=0}=0)`) and conditional queries (`P(Y_{X=1}=1 | X=0)`);
  - weighted linear combinations of queries;
  - one level of nested interventions (`Y_{M_{X=0}}`);
  - monotonicity constraints (`Y_{X=1} >= Y_{X=0}`).
- **Output:** a neutral, frozen syntax tree (`Assignment`, `Potential`, `Atom`, `Query`, `Expression`,
  `Monotonicity`) that validates itself on construction.
- **Formatting:** `format` writes nodes back as text, and `parse(format(node)) == node`.
- **Errors:** `QuerySyntaxError` reports the position and points at the offending character.
- **Requirements:** no dependencies; Python 3.10 or later.
