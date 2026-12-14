# ADR-0007: `build` is disposable, `scaffold` is write-once

- Status: Accepted
- Date: 2026-12-05

## Context

gantry generates two kinds of files. Some (grammars, IO classes, the design
space, scenario construction) follow from the TOML alone and should change
whenever it does. Others (discipline physics, the executor, the post-processing
script) start from a stub and then hold the user's own code.

## Decision

`gantry build` owns `lib/`. It wipes and rewrites it on every run, so files for
renamed or removed names disappear. Nothing hand-written ever lives there.

`gantry scaffold` writes starter files the user then owns. It opens every file
in exclusive mode and never overwrites or deletes one. It has no `--force` and
no `--only`: a rerun writes every seed that's missing and skips the rest. A
seed the user deletes comes back on the next run, which is accepted.

Scaffolded files have no `_scaffold` suffix, since users edit them in place.

## Options considered

- **Regenerate user files with a three-way merge.** Rejected: hidden state, and
  merges that go wrong silently. The type checker already shows what a TOML
  change broke.
- **`--force` on scaffold.** Rejected: one flag away from losing a user's work.
- **`--only` to pick seeds.** Removed: a rerun already writes only the missing
  files.

## Consequences

- Iterating on the TOML is safe: rebuild, then follow the type errors.
- When a TOML change affects a scaffolded file, the user updates it by hand or
  deletes it and scaffolds again.
- `docs/concepts.md` explains this split for users.

## References

- axwide/gantry-internal#70; #50, #63
