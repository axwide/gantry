"""Fail unless a solved project's run reached its reference optimum.

Usage: python check_optimum.py REFERENCE_TOML PROJECT_DIR

The upstream workflow runs this in the generated project's own environment, so
the check uses the newest GEMSEO rather than the one gantry pins. The pytest
test makes the same comparison in-process against the same reference.toml.
"""

import sys
import tomllib
from pathlib import Path

import numpy as np
from gemseo.optimization import OptimizationProblem


def main(reference_path: Path, project: Path) -> None:
    """Compare the run's optimum in ``project`` with ``reference_path``."""
    ref = tomllib.loads(reference_path.read_text())
    tol = {"rtol": ref["rtol"], "atol": ref["atol"]}
    problem = OptimizationProblem.from_hdf(project / ref["h5"])
    solution = problem.solution
    if solution is None:
        sys.exit(f"{ref['h5']} holds no solution")
    design = problem.design_space.convert_array_to_dict(solution.x_opt)

    print(f"objective = {solution.f_opt}, feasible = {solution.is_feasible}")
    errors = []
    if not solution.is_feasible:
        errors.append("the optimum is infeasible")
    if not np.isclose(solution.f_opt, ref["objective"], **tol):
        errors.append(f"objective = {solution.f_opt}, expected {ref['objective']}")
    for name, expected in ref["design"].items():
        if not np.allclose(design[name], expected, **tol):
            errors.append(f"{name} = {design[name]}, expected {expected}")
    if errors:
        sys.exit("Not the reference optimum: " + "; ".join(errors))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
