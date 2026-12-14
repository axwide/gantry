"""Fail unless a solved project's runs reached their reference optima or fronts.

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


def check_single(ref: dict, problem: OptimizationProblem) -> list[str]:
    """Compare a single-objective run's optimum with the reference optimum."""
    tol = {"rtol": ref["rtol"], "atol": ref["atol"]}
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
    return errors


def check_pareto(ref: dict, problem: OptimizationProblem) -> list[str]:
    """Compare a multi-objective run's Pareto front with the reference front."""
    from gemseo.algos.pareto.pareto_front import ParetoFront

    tol = {"rtol": ref["rtol"], "atol": ref["atol"]}
    front = ParetoFront.from_optimization_problem(problem)
    expected = ref["pareto"]
    print(f"pareto points = {len(front.f_optima)}, anchors = {front.f_anchors}")
    errors = []
    if len(front.f_optima) < expected["min_points"]:
        errors.append(
            f"{len(front.f_optima)} Pareto points, expected at least "
            f"{expected['min_points']}"
        )
    if not np.allclose(front.f_anchors, expected["anchors"], **tol):
        errors.append(f"anchors = {front.f_anchors}, expected {expected['anchors']}")
    return errors


def main(reference_path: Path, project: Path) -> None:
    """Compare each run in ``project`` with its entry in ``reference_path``."""
    errors = []
    for ref in tomllib.loads(reference_path.read_text())["results"]:
        problem = OptimizationProblem.from_hdf(project / ref["h5"])
        check = check_pareto if "pareto" in ref else check_single
        errors += [f"{ref['h5']}: {error}" for error in check(ref, problem)]
    if errors:
        sys.exit("Not the reference result: " + "; ".join(errors))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
