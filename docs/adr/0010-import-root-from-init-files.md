# ADR-0010: The import root comes from the `__init__.py` chain

- Status: Accepted
- Date: 2026-12-05

## Context

Scaffolded files import the generated `lib` package by an absolute path, so
gantry needs to know where imports start. It could ask the user, guess from
`pyproject.toml`, or add the folder to `sys.path` at run time.

## Decision

gantry walks up from `lib/` while each folder has an `__init__.py`. The first
folder without one is the import root, the same rule pytest and mypy use.
There's no `--import-root` override and no `--flat`. gantry never writes an
`__init__.py` outside `lib/`, so whether a user's folder is a package stays the
user's call. A `lib/` or scaffold folder outside the import root is a usage
error that explains the rule.

Generated scripts don't touch `sys.path`. Instead, `scaffold` prints how to run
them with uv: a plain folder runs as a script, a packaged project with
`uv run -m`. gantry reads `pyproject.toml` only to tell those cases apart.

## Options considered

- **An `--import-root` flag.** Rejected: the files already say it. To revisit
  if someone needs PEP 420 namespace packages.
- **`sys.path` manipulation in the executor.** Rejected: fragile and surprising
  in a user's project.

## Consequences

- The same layout rules apply to gantry's output as to the rest of the user's
  code.
- Moving generated files means scaffolding again, since the import path is
  baked in.

## References

- axwide/gantry-internal#64; #51
