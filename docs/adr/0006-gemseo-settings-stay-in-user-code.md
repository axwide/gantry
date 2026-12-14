# ADR-0006: GEMSEO settings stay in user code

- Status: Accepted
- Date: 2026-12-05

## Context

Scenarios have formulation settings (MDF, BiLevel and so on), algorithm
settings and driver options. GEMSEO 7 expresses these as Pydantic settings
models. Having a TOML file makes it tempting to put them there too, but a TOML
field that half-mirrors a GEMSEO settings model goes stale whenever GEMSEO
adds an option, and it hides GEMSEO's own validation and documentation.

## Decision

gantry exposes GEMSEO's full configuration surface and only removes
boilerplate. Formulation and algorithm settings are set in the scaffolded
executor with GEMSEO's settings objects, not in the TOML. The generated
scenario constructor takes one required `formulation_settings` model and passes
it through.

Generated code never overrides what the user's settings ask for. When a
setting makes GEMSEO drop something silently, gantry doesn't force it back or
read the settings to second-guess them. If GEMSEO should warn, that goes
upstream.

## Options considered

- **Mirror the settings in the TOML.** Rejected for the drift and duplication
  above.
- **Force `apply_to_system_level=True` on top-level-only BiLevel
  constraints.** Rejected: it would override an explicit user choice.

## Consequences

- Every GEMSEO option is available on day one of a GEMSEO release.
- `gantry validate` can only build the problem with default settings, so some
  setting-dependent errors appear only at run time.

## References

- axwide/gantry-internal#55, axwide/gantry-internal#74
