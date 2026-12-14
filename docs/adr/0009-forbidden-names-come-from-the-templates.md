# ADR-0009: Forbidden variable names come from the generated code

- Status: Accepted
- Date: 2026-12-05

## Context

Every variable becomes a field of the generated grammar and IO classes and a
parameter of functions that take every field. A variable named like something
those classes already define breaks the generated code. A hand-kept list of
forbidden names drifts every time a template changes.

## Decision

gantry collects the names a variable can't take from the generated code itself:
it renders the templates once with a placeholder field and walks the result
with `ast`. Names Pydantic reserves come from `dir(BaseModel)`. Only Pydantic's
protected prefixes are hardcoded, because they're private API.

A Hypothesis property test checks that whatever validation accepts generates
code that works. Every known clash is also an explicit `@example`. Tests don't
fix a seed; Hypothesis's `ci` profile derandomizes on CI by itself.

## Options considered

- **A hand-kept list of reserved names.** Rejected: it goes stale silently.

## Consequences

- Changing a template updates the forbidden names with no extra step.
- `reserved_names.py` depends on rendering templates, so it imports jinja2
  lazily.

## References

- #52, #69; `src/gemseo_gantry/reserved_names.py`
