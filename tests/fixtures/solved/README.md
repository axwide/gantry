# Solved projects

Fixture problems with real disciplines, for the numeric end-to-end test
(`tests/validation/test_solved_e2e.py`) and the upstream workflow. Each
directory here is named after a problem in `tests/fixtures/<name>.toml`. Both
generate `lib/` and the scaffold from that TOML, then run `fill_in.py`, which
edits the scaffolded files the way a user fills them in:

- `physics.py`: the physics, one function per discipline in `COMPUTE`.
  `fill_in.py` replaces each stub's `TODO(gantry): begin compute` ... `end
  compute` block with a call into it, and leaves the `jacobian` block alone,
  since the executor approximates the gradients by finite differences.
- `fill_in.toml`: real values for the executors' `TODO(gantry)` placeholder
  settings, keyed by variable name.
- `reference.toml`: one `[[results]]` entry per top-level scenario, each with
  the HDF5 file its run writes and the reference optimum (objective, design
  values and tolerances), or for a multi-objective problem the Pareto front's
  anchors and a minimum number of points.

Everything that runs, apart from the physics and the settings, is what gantry
generated. `fill_in.py` finds the spots by their `TODO(gantry)` tags, so the
wording around them can change freely. If a tag or a named setting goes
missing, it fails and says which one.

| problem | shape | reference |
|---|---|---|
| `sellar` | single level, MDF, SLSQP | Sellar's analytic optimum |
| `binh_korn` | two objectives, MDF, MNBI | Binh and Korn's analytic Pareto front anchors |
| `sobieski` | bilevel BCD, three sub-scenarios, COBYQA | GEMSEO's own Sobieski disciplines run without gantry |
| `sellar_suite` | two top-level MDF scenarios sharing Sellar's disciplines, SLSQP | Sellar's analytic optimum, and the analytic optimum with `x_1` held at 1 |

The pytest test checks the optima in-process against `reference.toml`. The
upstream workflow runs the shared `check_optimum.py` against the same file,
inside the generated project's environment, so it checks against the newest
GEMSEO. `fill_in.py` uses only the standard library, so it runs there too.
