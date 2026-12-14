# ADR-0012: CLI failures are always reported, with stable codes

- Status: Accepted
- Date: 2026-12-05

## Context

Every gantry command can fail for reasons the user must see, and tools and
scripts call gantry with `--json`. Ad hoc error printing in each command made
`--quiet` hide failures in some places, and JSON consumers had only message
text to match on.

## Decision

A command fails by raising `CliFailure` with one or more diagnostics.
`GantryCommand`, the class every command uses, turns it into JSON or Rich
output and exits with status 1. It owns the `--json` and `--quiet` handling.

`--quiet` hides success output only; failures always print.

Every diagnostic has a stable `code` from `DiagnosticCode` and, where it
applies, a `loc` with the TOML key path. Validation reports each error as its
own diagnostic. The codes are listed in `docs/cli.md`, and a test keeps that
list complete.

## Options considered

- **A plain `fail()` function per command.** Rejected in favour of one place
  that owns output and exit codes.
- **A `type` field next to `code`.** Dropped: the code alone is enough, and
  prefixed codes can group them later if needed.

## Consequences

- Scripts can match on codes rather than messages.
- Adding a failure path means adding a code and documenting it.

## References

- axwide/gantry-internal#51, axwide/gantry-internal#66; #60, #70
