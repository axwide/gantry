# ADR-0013: Multiple objectives use GEMSEO's `add_objective`

- Status: Accepted
- Date: 2026-12-05

## Context

Multi-objective optimization was first designed against GEMSEO 6.3, which had
no way to declare several objectives. That design generated a discipline that
concatenated the objectives (with coefficients) into a gantry-owned objective
variable. GEMSEO 7 added `add_objective`, which can be called repeatedly and
handles the concatenation and mixed minimize/maximize itself.

## Decision

The TOML has an `objectives` list, shaped like `constraints`, and the
generated scenario calls `add_objective` once per entry. The executor scaffold
picks MNBI when the objectives have more than one component in total.

Vector objectives are rejected on sub-scenarios for now: GEMSEO builds and runs
them under BiLevel, but the result is meaningless.

## Options considered

- **The 6.3 design with a generated concatenation discipline.** It still runs
  on GEMSEO 7 and gives the same Pareto front, but it is code gantry would own
  for something GEMSEO now does natively.

## Consequences

- No synthesized objective variables or coefficient fields in the TOML.
- GEMSEO names the combined objective (for example `f1_-f2`), and maximized
  components appear negated in its results.
- To revisit the sub-scenario restriction once GEMSEO rejects or supports it.

## References

- axwide/gantry-internal#11, axwide/gantry-internal#71; #72
