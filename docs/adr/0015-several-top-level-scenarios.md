# ADR-0015: A problem can hold several top-level scenarios, each with its own executor

- Status: Accepted
- Date: 2026-12-14

## Context

Users want a suite of related MDAO problems in one problem definition, such as
the same disciplines optimized over different design variables, or the same
problem under two formulations. The TOML already allowed any number of
`[scenarios.*]` tables, and `build` and `scaffold` already handled each
scenario that no other scenario nests. Validation still rejected more than one
such scenario, and it rejected any discipline used by two scenarios.

## Decision

Every scenario that no other scenario lists in its `disciplines` is a
top-level scenario. Each one gets its own `lib/<scenario>.py`,
`execute_<scenario>.py`, `postprocess_<scenario>.py`, results file and
`xdsm_<scenario>.html`, the last one even when there's only one top-level
scenario.

Top-level scenarios can share disciplines and sub-scenarios, since each
executor builds its own instances. Within one top-level scenario, including its
sub-scenarios, a discipline is still used once: reusing it there needs GEMSEO
namespaces. Checks that concern one executor, such as clashing names, look at
one top-level scenario at a time, and the GEMSEO build in `validate` builds
each top-level scenario on its own, as its executor does.

`validate` names the top-level scenarios when there are several, because a
sub-scenario left out of its parent's `disciplines` becomes one of them
silently.

## Options considered

- **Mark top-level scenarios explicitly** (a `top_level` flag or a
  `[suites.*]` table). It would catch the forgotten sub-scenario, but the
  nesting already says which scenarios are top-level, so the flag repeats it.
- **A `[[scenario]]` array instead of `[scenarios.*]` tables.** Scenario names
  have to be unique anyway, so an array adds nothing.
- **A generated script that runs the whole suite.** Each executor already
  exposes `execute_<scenario>()`, and how a project runs its studies is the
  user's call (ADR-0002).
- **Per-scenario settings, bounds or defaults in the TOML.** Settings stay in
  code (ADR-0006). Other bounds go through the generated constructor's
  `design_space` argument.

## Consequences

- Suites need no new TOML syntax.
- A forgotten sub-scenario turns into a top-level scenario with its own
  executor instead of an error. The `validate` output is the only signal.
- Reusing a discipline inside one top-level scenario, and designing one point
  for several operating cases, remain open questions.

## References

- axwide/gantry-internal#83 (this decision), axwide/gantry-internal#2
  (namespaces), axwide/gantry-internal#32 (multi-case design); #79
