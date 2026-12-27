# ADR-0017: A scenario without an objective is sampled

- Status: Accepted
- Date: 2026-12-26

## Context

Some studies only evaluate the disciplines over a design space and record
outputs: design exploration, sensitivity analysis, or checking a model before
optimizing it. The TOML required an objective, so users had to invent one.
GEMSEO's `MDOScenario` refuses to run without an objective, even with a design
of experiments (DOE). Its `EvaluationScenario` needs none, but it takes no
constraints and only DOE algorithms, and its results can't be loaded as an
`OptimizationProblem`.

## Decision

`objectives` is optional. A top-level scenario without any is generated as an
`EvaluationScenario`, with a DOE placeholder in its executor and a
post-processing script that loads the samples as a dataset. It needs at least
one observable and can't have constraints. It may nest sub-scenarios, but those
each need an objective, since the bilevel formulations optimize them.

Its design variables need no `default_value`, because a DOE has no starting
point. Missing bounds are a warning rather than an error: the LHS placeholder
needs them, but a DOE over the user's own points doesn't.

A forgotten objective is no longer an error in itself. `validate` still fails
when the scenario has constraints or lacks observables, and otherwise warns
that the scenario will be sampled. `build` and `scaffold` show the same warning.

## Options considered

- **An explicit `kind = "sampling"` key.** It would catch every forgotten
  objective, but the missing objective already says the same thing.
- **Only a note in `validate`'s output, no warning.** It would spare deliberate
  sampling studies a warning on every run, but `build`, `scaffold` and `--json`
  wouldn't show it, and a forgotten objective changes the generated code.
- **Turn constraints into observables.** Rejected: the operator and value would
  be dropped silently.
- **Generate an `EvaluationScenario` for every scenario scaffolded with a DOE.**
  Rejected: a scenario with an objective has an optimum worth reporting, and the
  user may switch it to an optimizer.

## Consequences

- One problem can hold an optimization and a sampling study of the same
  disciplines side by side.
- Adding an objective later changes the generated scenario's class, so the
  write-once executor and post-processing script have to be adapted or
  scaffolded again.
- `EvaluationScenario` also accepts a random space, which random variables
  could build on.

## References

- axwide/gantry-internal#87 (this decision), axwide/gantry-internal#79 (random
  variables)
