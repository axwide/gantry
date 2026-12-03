# Solved projects

Fixture problems with real disciplines, for the numeric end-to-end test
(`tests/validation/test_solved_e2e.py`) and the upstream workflow. Each
directory here is named after a problem in `tests/fixtures/<name>.toml`. Both
generate `lib/` and the scaffold from that TOML, then copy the directory's
files over the scaffolded ones, the way a user fills in the stubs:

- `disciplines/*_scaffold.py`: the physics.
- `execute_*.py`: the scaffolded executor with real settings in place of the
  placeholders.
- `check_optimum.py`: reads the run's HDF5 file and fails unless the optimum
  matches the reference solution.

| problem | shape | reference |
|---|---|---|
| `sellar` | single level, MDF, SLSQP | Sellar's analytic optimum |
| `sobieski` | bilevel BCD, three sub-scenarios, COBYQA | GEMSEO's own Sobieski disciplines run without gantry |

`check_optimum.py` runs in the generated project's environment, so the upstream
workflow can use it against the newest GEMSEO.
