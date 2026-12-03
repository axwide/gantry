"""Fail unless Sellar.h5 holds the known Sellar optimum.

Runs in the generated project, next to Sellar.h5, with that project's GEMSEO.
"""

import sys
from pathlib import Path

import numpy as np
from gemseo.optimization import OptimizationProblem

# Sellar's optimum: x_1 = 0, z = (1.9776, 0), obj = 3.18339.
EXPECTED_OBJECTIVE = 3.18339
EXPECTED_DESIGN = {"x_1": [0.0], "z": [1.97764, 0.0]}
TOLERANCE = 1e-3

problem = OptimizationProblem.from_hdf(Path(__file__).parent / "Sellar.h5")
solution = problem.solution
assert solution is not None, "Sellar.h5 holds no solution"
design = problem.design_space.convert_array_to_dict(solution.x_opt)

print(f"obj = {solution.f_opt}, feasible = {solution.is_feasible}")
for name, value in design.items():
    print(f"{name} = {value}")

errors = []
if not solution.is_feasible:
    errors.append("the optimum is infeasible")
if abs(solution.f_opt - EXPECTED_OBJECTIVE) > TOLERANCE:
    errors.append(f"obj = {solution.f_opt}, expected {EXPECTED_OBJECTIVE}")
for name, expected in EXPECTED_DESIGN.items():
    if not np.allclose(design[name], expected, atol=TOLERANCE):
        errors.append(f"{name} = {design[name]}, expected {expected}")
if errors:
    sys.exit("Not the Sellar optimum: " + "; ".join(errors))
