# ADR-0014: Gradients default to finite differences per discipline

- Status: Accepted
- Date: 2026-12-05

## Context

Gradient-based optimizers need derivatives. Users may never write analytic
Jacobians, so the generated code has to work without them, while still making
it easy to add them discipline by discipline.

## Decision

The executor scaffold calls `set_jacobian_approximation()` on each discipline,
rather than asking the scenario for finite differences. Every scaffolded
discipline gets a full `_compute_jacobian` stub, one zero block per
output/input pair with the TOML's shapes, ending in `raise
NotImplementedError`. GEMSEO only calls the stub once the user deletes that
discipline's approximation line, so the raise keeps an unfinished stub from
passing for a real Jacobian. There's no TOML field for this.

## Options considered

- **Scenario-level finite differences.** Rejected: it's all or nothing, so a
  user can't switch one discipline to analytic derivatives.
- **Assume users write Jacobians.** Rejected: defaults must run without them.

## Consequences

- A freshly scaffolded problem runs with gradient-based algorithms.
- Discipline-level approximation uses grammar defaults for inputs it doesn't
  differentiate, which can mislead BiLevel formulations.
- Which variables belong in the stub for non-float types is still open.

## References

- axwide/gantry-internal#38, axwide/gantry-internal#42, axwide/gantry-internal#72; #65
