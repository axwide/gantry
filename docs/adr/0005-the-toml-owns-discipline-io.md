# ADR-0005: The TOML declares discipline inputs and outputs

- Status: Accepted
- Date: 2026-12-04

## Context

GEMSEO 7 offers two ways to declare a discipline's interface. The classic one
is a `Discipline` with grammars. The newer `BaseModelDiscipline` infers inputs
and outputs from Pydantic models in code. gantry's premise is that a problem
definition in TOML describes every variable and which discipline reads and
writes it, and that code is generated from it.

## Decision

Generated disciplines stay plain `Discipline` subclasses with a
`PydanticGrammar` per side, and those grammars are generated from the TOML. The
TOML remains the single source of a discipline's inputs and outputs.

A discipline implemented elsewhere (a MATLAB wrapper, a surrogate, an existing
GEMSEO discipline) is declared in the TOML like any other. The user ignores its
stub and passes their own `Discipline` into the scenario's disciplines, wrapping
it in GEMSEO's `RemappingDiscipline` themselves if the names differ.

## Options considered

- **Adopt `BaseModelDiscipline`.** It infers I/O from code, which inverts
  gantry's model. That route is GEMSEO's to develop.
- **A `kind` field for external disciplines, with generated remapping and
  checks.** Rejected: GEMSEO already handles this, and the TOML entry plus
  passing the discipline in covers it.
- **An opt-in runtime check that `_run` actually reads every declared input.**
  Prototyped and rejected: an unused input is the user's responsibility.

## Consequences

- Changing a variable means editing the TOML and rebuilding, and the type
  checker then shows every discipline that needs updating.
- gantry doesn't follow GEMSEO's move toward model-defined disciplines.

## References

- axwide/gantry-internal#55 (option C), axwide/gantry-internal#34, axwide/gantry-internal#35, axwide/gantry-internal#36
