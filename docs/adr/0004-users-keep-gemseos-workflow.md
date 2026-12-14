# ADR-0004: Users write disciplines the plain GEMSEO way

- Status: Accepted
- Date: 2026-12-08

## Context

gantry generates a base class for every discipline and a stub the user fills
in. That base could take over more of the work, for example by overriding
`_run` itself and calling a gantry hook with typed inputs. It would save a line
or two per discipline, but the user would then be writing gantry disciplines
rather than GEMSEO ones, and GEMSEO's documentation, examples and debugging
habits would stop applying directly.

## Decision

gantry assists and never changes how users use GEMSEO. A scaffolded discipline
overrides `_run` (and `_compute_jacobian` when it has analytic derivatives),
exactly as GEMSEO documents. The generated base only wires grammars and
defaults.

Typed IO is plain dataclasses. The user writes `Inputs(**input_data)` at the
start of `_run` and returns `vars(outputs)` at the end. There is no
`from_dict`, no dict subclass for outputs and no hook between GEMSEO and the
user's code.

## Options considered

- **A template-method hook such as `_run_from_inputs(inputs) -> outputs`.**
  Rejected: it hides `_run`, the method every GEMSEO user knows.
- **Richer IO classes with conversion helpers.** Rejected: dataclasses with
  `**` and `vars` already do the job, and nobody has to learn a gantry API.

## Consequences

- Anything that works in a GEMSEO discipline works in a gantry one, and a
  gantry discipline can leave gantry without changes.
- The two lines of IO conversion stay in user code.
- Code reviews shouldn't suggest moving user code out of `_run`.

## References

- Scaffold template: `src/gemseo_gantry/generator/templates/discipline_scaffold.jinja`
