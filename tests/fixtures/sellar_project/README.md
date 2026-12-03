# Sellar with real disciplines

A finished gantry project for the numeric end-to-end test
(`tests/validation/test_sellar_e2e.py`) and the upstream workflow. They
generate `lib/` and the scaffold from `sellar.toml`, then copy the files here
over the scaffolded ones, the way a user fills in the stubs:

- `disciplines/*_scaffold.py`: the Sellar physics.
- `execute_Sellar.py`: the scaffolded executor with a real iteration budget.
- `check_optimum.py`: reads `Sellar.h5` and fails unless the optimum matches
  the known Sellar solution.

`check_optimum.py` runs in the generated project's environment, so the upstream
workflow can use it against the newest GEMSEO.
