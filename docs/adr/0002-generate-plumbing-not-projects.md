# ADR-0002: gantry generates problem plumbing, never project scaffolding

- Status: Accepted
- Date: 2026-12-04

## Context

gantry turns a problem TOML into code that plugs a problem into GEMSEO. It
would be easy to keep going: a `conftest.py` for testing the disciplines,
pytest settings, a `pyproject.toml`, CI, or a whole project skeleton from a
template such as copier-gemseo. Each of those was proposed at some point.

Users bring gantry into projects that already have a shape: a package layout,
a test setup, a CI pipeline, conventions of their own. Anything gantry writes
outside the problem's own code competes with that.

## Decision

gantry generates the plumbing for one problem: grammars, IO classes, the
design space and scenario construction, which `build` regenerates. It also
scaffolds starter files that the user then owns: a stub per discipline, a
script that runs the scenario and one that post-processes its results. Those
are written once as a starting point and never touched again (ADR-0007). The
user drops all of this into their own project. gantry
does not write project or test scaffolding (test configuration, fixtures,
`pyproject.toml`, CI files, `.gitignore` entries) and does not dictate how the
surrounding project is laid out.

## Options considered

- **Generate a `conftest.py` with fixtures for the generated disciplines.**
  Rejected: it puts gantry inside the user's test setup, which it has no
  business shaping.
- **Offer a copier-gemseo project skeleton around the generated code.**
  Rejected for the same reason. A user who wants a template can use one
  directly.

## Consequences

- gantry works the same in a fresh folder and in a large existing project.
- Users set up testing and packaging themselves. The docs can show how, but
  gantry doesn't do it for them.
- Related rules follow from this one: gantry never writes an `__init__.py`
  outside `lib/` (ADR-0010) and never edits the user's `.gitignore`.

## References

- axwide/gantry-internal#55, axwide/gantry-internal#60
