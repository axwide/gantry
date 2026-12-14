# ADR-0008: Generated names come from one word split

- Status: Accepted
- Date: 2026-12-04

## Context

TOML keys for disciplines and scenarios are free-form (`beam mass`,
`BeamMass`, `beam-mass`). gantry needs a class name and a module name for each,
and both must agree with each other and with how references to them resolve.

## Decision

A discipline or scenario key is split into words once (at case changes, then by
slugifying). The PascalCase class name and the snake_case module name are both
built from those words. The model stores both, `name` and `module`. Every
generated file name is snake_case, in `lib/` and outside it; class names are
PascalCase.

Acronyms lose their capitals (`MDAThing` becomes `MdaThing` and `mda_thing`).
Variable names are slugified but not split at case changes, so symbols such as
`AoA` survive.

## Options considered

- **Derive snake_case from the PascalCase form.** Rejected as indirect: two
  conversions where one split suffices.
- **Keep acronyms upper-case.** Rejected: word boundaries are what matter, and
  preserving acronyms makes the split ambiguous.

## Consequences

- PascalCase isn't idempotent for adjacent one-letter words (`o_b` becomes
  `OB`, then `Ob`). Accepted without special handling.
- Validation must reject keys that collide once normalized, which it does.

## References

- #50; `src/gemseo_gantry/naming.py`
