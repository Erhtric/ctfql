# Changelog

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
