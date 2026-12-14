# ADR-0011: Validation leans on GEMSEO's own checks

- Status: Accepted
- Date: 2026-12-05

## Context

gantry used to check the problem itself: bounds, objective and constraint
outputs, duplicate names. An audit against GEMSEO 7 found that GEMSEO catches
many of these when the problem is constructed, so gantry's copies were
duplicate work that could disagree with GEMSEO.

## Decision

`gantry validate` runs in two layers. First gantry's own checks, which cover
what only gantry knows (TOML structure, references, names that won't generate,
features gantry doesn't support). If they pass, gantry builds the problem in
GEMSEO with dummy disciplines and reports GEMSEO's errors with the TOML entry
put in front.

gantry doesn't rewrite GEMSEO's messages or work around its behaviour, such as
stopping at the first error. An unclear message or a limit gets an internal
issue and an upstream report instead.

Some rules stay gantry's own because GEMSEO allows them: one producer per
variable across the whole problem, and equal bounds as a warning on any
variable.

## Options considered

- **Keep every check in gantry.** Rejected: duplicated logic that drifts from
  GEMSEO's.
- **Collect all of GEMSEO's errors at once.** Rejected: it would mean working
  around GEMSEO internals.

## Consequences

- Errors match what users see at run time, and improve when GEMSEO's do.
- Some errors are only reported one at a time.
- Validation runs GEMSEO, which makes it slower than pure TOML checks.

## References

- axwide/gantry-internal#56, axwide/gantry-internal#68; #54
