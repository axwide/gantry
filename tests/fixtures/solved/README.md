# Solved projects

Fixture problems with real disciplines, for the numeric end-to-end test
(`tests/validation/test_solved_e2e.py`) and the upstream workflow. Each
directory here is named after a problem in `tests/fixtures/<name>.toml`. Both
generate `lib/` and the scaffold from that TOML, then run `fill_in.py`, which
edits the scaffolded files the way a user fills them in:

- `physics.py`: the physics, one function per discipline in `COMPUTE`.
  `fill_in.py` replaces each stub's computation block (between the "Start of
  your analysis computation" and "End" markers, plus the
  `raise NotImplementedError`) with a call into it.
- `fill_in.toml`: the executor's placeholder settings and their real values.
- `reference.toml`: the reference optimum (objective, design values and
  tolerances) and the HDF5 file the run writes it to.

Everything that runs, apart from the physics and the settings, is what gantry
generated. If a scaffold template changes so that a marker or placeholder
moves, `fill_in.py` fails and says which one.

| problem | shape | reference |
|---|---|---|
| `sellar` | single level, MDF, SLSQP | Sellar's analytic optimum |
| `sobieski` | bilevel BCD, three sub-scenarios, COBYQA | GEMSEO's own Sobieski disciplines run without gantry |

The pytest test checks the optimum in-process against `reference.toml`. The
upstream workflow runs the shared `check_optimum.py` against the same file,
inside the generated project's environment, so it checks against the newest
GEMSEO. `fill_in.py` uses only the standard library, so it runs there too.
