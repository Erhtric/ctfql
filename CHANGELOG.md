# Changelog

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
