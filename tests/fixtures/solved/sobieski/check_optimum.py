"""Fail unless SystemScenario.h5 holds the reference Sobieski bilevel optimum.

Runs in the generated project, next to SystemScenario.h5, with that project's
GEMSEO.
"""

import sys
from pathlib import Path

import numpy as np
from gemseo.optimization import OptimizationProblem

# BiLevel BCD with the settings in execute_SystemScenario.py and GEMSEO's own
# Sobieski disciplines, without gantry, on 6.3.3 and 7.0.0rc0. The range y_4 is
# maximized, so GEMSEO stores the objective as -y_4.
EXPECTED_OBJECTIVE = -4511.25
EXPECTED_DESIGN = {"x_shared": [0.09, 60000.0, 1.4, 2.5, 70.0, 1500.0]}
RTOL = 1e-3

problem = OptimizationProblem.from_hdf(Path(__file__).parent / "SystemScenario.h5")
solution = problem.solution
assert solution is not None, "SystemScenario.h5 holds no solution"
design = problem.design_space.convert_array_to_dict(solution.x_opt)

print(f"{problem.objective.name} = {solution.f_opt}, feasible = {solution.is_feasible}")
for name, value in design.items():
    print(f"{name} = {value}")

errors = []
if not solution.is_feasible:
    errors.append("the optimum is infeasible")
if not np.isclose(solution.f_opt, EXPECTED_OBJECTIVE, rtol=RTOL):
    errors.append(f"objective = {solution.f_opt}, expected {EXPECTED_OBJECTIVE}")
for name, expected in EXPECTED_DESIGN.items():
    if not np.allclose(design[name], expected, rtol=RTOL):
        errors.append(f"{name} = {design[name]}, expected {expected}")
if errors:
    sys.exit("Not the reference Sobieski optimum: " + "; ".join(errors))
