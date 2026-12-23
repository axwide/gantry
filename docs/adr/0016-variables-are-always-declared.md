# ADR-0016: Every variable is declared, and a name is enough

- Status: Accepted
- Date: 2026-12-22

## Context

Writing the problem TOML should take little typing. Many variables are plain
real scalars, so most of a `[[variables]]` entry can be left to defaults. The
question was how far to take that: a discipline already names its inputs and
outputs, so gantry could create any variable it finds there without a
`[[variables]]` entry at all.

## Decision

Every variable that a discipline or scenario uses has a `[[variables]]` entry.
A name without one is an error, with a "did you mean" hint when a declared name
is close.

The entry itself needs only a `name`. `data_type` defaults to `"real"` and
`dimension` to 1, as in GEMSEO, and leaving out `unit` or `description` gives
no warning. Only what gantry can't guess is asked for on top: a starting point
for a numeric design variable, and the categories of a categorical variable.

## Options considered

- **Create undeclared variables implicitly.** Rejected: a typo in a
  discipline's inputs would become a new, unconnected variable instead of an
  error.
- **Keep warning about a missing `unit`.** Rejected: nothing depends on the
  unit beyond the generated descriptions, and silencing the warning meant
  writing `unit = ""` on every variable without one.

## Consequences

- Misspelled names are caught by `gantry validate`.
- A problem repeats each variable name at least once more than it strictly
  has to.

## References

- axwide/gantry-internal#65
